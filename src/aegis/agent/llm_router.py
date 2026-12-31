"""Cost-aware LLM Router supporting offline mock, Ollama (Tier 1), and frontier APIs (Tier 2)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import httpx

from aegis.config import AegisSettings, get_settings
from aegis.contracts.workflow import TriageTier


@dataclass(frozen=True)
class LLMResponse:
    """Normalized LLM generation result with token & cost accounting."""

    content: str
    token_input: int
    token_output: int
    estimated_cost_usd: float
    model_name: str


class LLMRouter:
    """Routes synthesis calls across Tier 0 (none), Tier 1 (Ollama/mock), and Tier 2 (API/mock)."""

    def __init__(self, settings: AegisSettings | None = None) -> None:
        self.settings = settings or get_settings()

    @staticmethod
    def estimate_cost(tier: TriageTier, token_in: int, token_out: int) -> float:
        """Compute estimated USD cost by tier and token counts."""
        if tier == "deterministic":
            return 0.0
        if tier == "local_small":
            # Local 8B inference has $0 API token cost
            return 0.0
        # Tier 2 frontier_api approximate blended pricing ($0.15/1M in, $0.60/1M out)
        cost = (token_in * 0.00000015) + (token_out * 0.00000060)
        return round(cost, 6)

    def generate(
        self,
        tier: TriageTier,
        system_prompt: str,
        user_prompt: str,
        evidence_context: dict[str, Any] | None = None,
    ) -> LLMResponse:
        """Dispatch prompt to the configured backend for the requested tier."""
        if tier == "deterministic":
            raise ValueError("Tier 0 (deterministic) must not invoke LLMRouter.generate().")

        mode = self.settings.llm_mode
        if mode == "mock":
            return self._mock_generate(tier, system_prompt, user_prompt, evidence_context or {})
        if mode == "ollama" or (
            tier == "local_small" and mode not in {"openai_compat", "anthropic"}
        ):
            return self._ollama_generate(system_prompt, user_prompt)
        if self.settings.frontier_provider == "anthropic" or mode == "anthropic":
            return self._anthropic_generate(system_prompt, user_prompt)
        return self._openai_compat_generate(system_prompt, user_prompt)

    def _mock_generate(
        self,
        tier: TriageTier,
        system_prompt: str,
        user_prompt: str,
        ctx: dict[str, Any],
    ) -> LLMResponse:
        """Deterministic offline mock synthesis for tests and CI."""
        ring_score = float(ctx.get("ring_score", 0.5))
        hard_rules: list[str] = list(ctx.get("hard_rule_hits", []))
        citations: list[dict[str, Any]] = list(ctx.get("available_citations", []))
        has_evidence = bool(ctx.get("has_evidence", True))

        if not has_evidence:
            decision = "insufficient_evidence"
            rationale = "Insufficient temporal evidence prior to cutoff to determine fraud risk."
        elif ring_score >= 0.70 or len(hard_rules) >= 2:
            decision = "freeze_account"
            rationale = (
                f"High-risk fraud indicators observed (ring_score={ring_score:.4f}) "
                f"with rules {hard_rules}."
            )
        elif ring_score >= 0.45 or len(hard_rules) >= 1:
            decision = "manual_review"
            rationale = (
                f"Suspicious or ambiguous risk profile (ring_score={ring_score:.4f}, "
                f"rules={hard_rules}); escalating for analyst review."
            )
        else:
            decision = "approve"
            rationale = f"Low-to-moderate risk profile (ring_score={ring_score:.4f})."

        payload = {
            "decision": decision,
            "risk_score": round(max(0.0, min(1.0, ring_score)), 4),
            "rationale": rationale,
            "citations": citations[:5],
            "hard_rule_hits": hard_rules,
        }
        content = json.dumps(payload)
        tok_in = max(50, len(system_prompt + user_prompt) // 4)
        tok_out = max(40, len(content) // 4)
        return LLMResponse(
            content=content,
            token_input=tok_in,
            token_output=tok_out,
            estimated_cost_usd=self.estimate_cost(tier, tok_in, tok_out),
            model_name=f"mock-{tier}",
        )

    def _ollama_generate(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        """Call local Ollama /api/chat endpoint for Tier 1 (8B model)."""
        url = f"{self.settings.ollama_base_url.rstrip('/')}/api/chat"
        body = {
            "model": self.settings.ollama_model,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(url, json=body)
            resp.raise_for_status()
            data = resp.json()
        content = str(data.get("message", {}).get("content", "{}"))
        tok_in = int(data.get("prompt_eval_count", len(system_prompt + user_prompt) // 4))
        tok_out = int(data.get("eval_count", len(content) // 4))
        return LLMResponse(
            content=content,
            token_input=tok_in,
            token_output=tok_out,
            estimated_cost_usd=0.0,
            model_name=self.settings.ollama_model,
        )

    def _openai_compat_generate(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        """Call OpenAI-compatible /chat/completions endpoint for Tier 2."""
        import re
        import time

        url = f"{self.settings.frontier_base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.frontier_api_key}",
            "Content-Type": "application/json",
        }
        if "json" not in (system_prompt + user_prompt).lower():
            system_prompt = f"{system_prompt}\nRespond with a valid JSON object only."
        system_prompt = (
            f"{system_prompt}\n"
            "Do not call any tools or functions. Output only the final JSON object."
        )
        body = {
            "model": self.settings.frontier_model,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        data: dict[str, object] | None = None
        with httpx.Client(timeout=60.0) as client:
            for attempt in range(5):
                try:
                    resp = client.post(url, headers=headers, json=body)
                    if resp.status_code in {429, 500, 502, 503, 504} and attempt < 4:
                        retry_after = resp.headers.get("retry-after")
                        if retry_after:
                            wait_s = float(retry_after) + 1.0
                        else:
                            match = re.search(r"try again in ([0-9.]+)s", resp.text)
                            wait_s = (
                                (float(match.group(1)) + 1.0)
                                if match
                                else float(2 ** (attempt + 2))
                            )
                        time.sleep(min(wait_s, 60.0))
                        continue
                    if (
                        resp.status_code == 400
                        and (
                            "tool_use_failed" in resp.text
                            or "json_validate_failed" in resp.text
                        )
                        and attempt < 4
                    ):
                        body["temperature"] = 0.2
                        continue
                    if resp.is_error:
                        raise RuntimeError(f"API error {resp.status_code}: {resp.text}")
                    data = resp.json()
                    break
                except httpx.TransportError:
                    if attempt == 4:
                        raise
                    time.sleep(float(2 ** (attempt + 1)))
        if data is None:
            raise RuntimeError("API call failed after retries")
        content = str(data["choices"][0]["message"]["content"])  # type: ignore[index]
        usage = data.get("usage", {})
        tok_in = int(
            usage.get("prompt_tokens", len(system_prompt + user_prompt) // 4)  # type: ignore[union-attr]
        )
        tok_out = int(usage.get("completion_tokens", len(content) // 4))  # type: ignore[union-attr]
        return LLMResponse(
            content=content,
            token_input=tok_in,
            token_output=tok_out,
            estimated_cost_usd=self.estimate_cost("frontier_api", tok_in, tok_out),
            model_name=self.settings.frontier_model,
        )

    def _anthropic_generate(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        """Call Anthropic /v1/messages endpoint for Tier 2."""
        url = f"{self.settings.frontier_base_url.rstrip('/')}/v1/messages"
        headers = {
            "x-api-key": self.settings.frontier_api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        body = {
            "model": self.settings.frontier_model,
            "max_tokens": 1024,
            "temperature": 0.0,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(url, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json()
        blocks = data.get("content", [])
        content = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        usage = data.get("usage", {})
        tok_in = int(usage.get("input_tokens", len(system_prompt + user_prompt) // 4))
        tok_out = int(usage.get("output_tokens", len(content) // 4))
        return LLMResponse(
            content=content,
            token_input=tok_in,
            token_output=tok_out,
            estimated_cost_usd=self.estimate_cost("frontier_api", tok_in, tok_out),
            model_name=self.settings.frontier_model,
        )
