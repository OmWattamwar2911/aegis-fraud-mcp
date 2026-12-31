<p align="center">
  <img src="assets/banner.svg" alt="aegis-fraud-mcp — Cascading LangGraph Fraud-Investigation Agent" width="100%" />
</p>

<p align="center">
  <a href="https://omwattamwar2911.github.io/aegis-fraud-mcp/"><img src="https://img.shields.io/badge/Live_Showcase-GitHub_Pages-FF6B50?style=flat-square&labelColor=111111" alt="Live Showcase" /></a>
  <img src="https://img.shields.io/badge/Python-3.13-1A1A1A?style=flat-square&labelColor=111111" alt="Python 3.13" />
  <img src="https://img.shields.io/badge/Tests-33_pytest-1A1A1A?style=flat-square&labelColor=111111" alt="33 pytest" />
  <img src="https://img.shields.io/badge/Live_Groq-openai%2Fgpt--oss--20b-FF6B50?style=flat-square&labelColor=111111" alt="Live Groq openai/gpt-oss-20b" />
</p>

<p align="center">
  <a href="#what-this-is--how-to-try-it">What This Is</a> &middot;
  <a href="#design--architecture">Design</a> &middot;
  <a href="#live-benchmark-results">Benchmarks</a> &middot;
  <a href="#live-llm-hardening">Hardening</a> &middot;
  <a href="#getting-started--repository-layout">Getting Started</a> &middot;
  <a href="#limits">Limits</a>
</p>

---

`aegis-fraud-mcp` is a local cascading fraud-investigation agent built with Python (`>=3.11`, tested on Python 3.13), LangGraph, Pydantic / `pydantic-settings` (`AEGIS_` prefix), `httpx`, temporal SQLite, NetworkX (with optional PyTorch Geometric GraphSAGE and deterministic heuristic fallback), and a read-only FastMCP tool server. It investigates accounts and merchants at a strict point-in-time cutoff (`as_of_timestamp`), skips LLM calls on clear-cut cases, and enforces deterministic Policy-as-Code citation verification before emitting a structured `FraudReport`.

---

## What This Is & How to Try It

> `aegis-fraud-mcp` is a local Python library, CLI benchmark suite, and FastMCP tool server (not a hosted web app).

### Zero-Key Quickstart (Offline Mock + Tests)

Clear any session `AEGIS_FRONTIER_*` environment variables before running `pytest` so `test_get_settings_defaults` observes default empty settings:

```powershell
git clone https://github.com/OmWattamwar2911/aegis-fraud-mcp.git
cd aegis-fraud-mcp
pip install -e .  # or pip install -e ".[dev]" for pytest and ruff
Remove-Item Env:AEGIS_FRONTIER_API_KEY, Env:AEGIS_FRONTIER_BASE_URL, Env:AEGIS_FRONTIER_MODEL -ErrorAction SilentlyContinue
pytest
```

### Live Groq Benchmark

Supply your own `AEGIS_FRONTIER_API_KEY`, `AEGIS_FRONTIER_BASE_URL` (`https://api.groq.com/openai/v1`), and `AEGIS_FRONTIER_MODEL` (`openai/gpt-oss-20b`), then run:

```powershell
python -m aegis.eval.run_benchmarks --quick 20 --mode all --backend-mode api
```

### Single Investigation & MCP Server

Seed the synthetic SQLite database (`data/aegis_fraud.db`), run a single point-in-time investigation via `aegis.cli`, or start the read-only `FastMCP` server from `aegis.mcp.server`:

```powershell
# Seed synthetic database
python -c "from aegis.storage.seed import seed_synthetic_database; seed_synthetic_database('data/aegis_fraud.db')"

# Run a single investigation (CLI)
python -m aegis.cli investigate --entity-id acc_ring_001 --as-of 2026-06-01T12:00:00+00:00 --mode cascading --backend-mode mock

# Start the read-only FastMCP server (stdio transport)
python -c "from aegis.mcp.server import create_mcp_server; create_mcp_server('data/aegis_fraud.db').run()"
```

---

## Design & Architecture

Every investigation in [workflow.py](file:///C:/Users/OM%20WATTAMWAR/aegis-fraud-mcp/src/aegis/agent/workflow.py) runs the same four stages: gather point-in-time evidence via read-only MCP tools, pick a routing tier in [nodes.py](file:///C:/Users/OM%20WATTAMWAR/aegis-fraud-mcp/src/aegis/agent/nodes.py), synthesize a report via [llm_router.py](file:///C:/Users/OM%20WATTAMWAR/aegis-fraud-mcp/src/aegis/agent/llm_router.py) when needed, and verify every cited ID and metric before finalizing.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'background': '#050505', 'primaryColor': '#111111', 'primaryTextColor': '#EBEBEB', 'primaryBorderColor': '#333333', 'lineColor': '#666666', 'secondaryColor': '#1A1A1A', 'tertiaryColor': '#111111', 'edgeLabelBackground': '#111111'}}}%%
flowchart TD
    REQ["Investigation Request (entity_id, as_of_timestamp, case_id)"] --> EV["Temporal and Graph Evidence (SQLite + NetworkX / GNN fallback)"]
    EV --> MCP["Read-Only MCP Tool Server (5 temporal tools + memo sanitizer)"]
    MCP --> TR["Cascading Router (src/aegis/agent/llm_router.py)"]

    TR -->|Tier 0: deterministic| DET["deterministic_resolve (src/aegis/agent/nodes.py)"]
    TR -->|Tier 1: local_small - Ollama locally or API in api mode| SYN["llm_synthesize (src/aegis/agent/nodes.py)"]
    TR -->|Tier 2: frontier_api - OpenAI-compatible /chat/completions| SYN

    SYN --> NORM["Deterministic Normalization (decision alias map + null-safe risk_score)"]
    DET --> VER["CitationVerifier (src/aegis/agent/citation_verifier.py)"]
    NORM --> VER

    VER -->|Pass| REP["Pydantic FraudReport"]
    VER -->|Fail, retry_count <= 1| SYN
    VER -->|Fail, retry_count > 1| FB["fallback_manual_review (forced manual_review)"]
    FB --> REP
    REP --> EVAL["Eval & Tracing (OTel JSONL + 150-scenario benchmark)"]

    style TR fill:#111111,stroke:#FF6B50,color:#EBEBEB
    style REP fill:#111111,stroke:#FF6B50,color:#EBEBEB
```

### Routing Modes (`--mode`)

`WorkflowNodes.triage_route` and `select_triage_tier` in [nodes.py](file:///C:/Users/OM%20WATTAMWAR/aegis-fraud-mcp/src/aegis/agent/nodes.py) support three routing modes:

| Mode | Routing Behavior | Trade-offs |
| --- | --- | --- |
| `cascading` | Resolves clear low-risk (`ring_score < 0.15`, no hard rules) and clear high-risk (`ring_score > 0.95`, with hard rules) cases at Tier 0 `deterministic`; sends high-dollar (`>= $10,000`) or mid-band (`0.45 <= ring_score <= 0.65`) cases to Tier 2 `frontier_api`; routes remaining cases to Tier 1 `local_small`. | Lowest cost and lowest median latency because Tier 0 avoids LLM calls on obvious cases while reserving LLM synthesis for uncertain or high-value cases. |
| `tier1_only` | Forces every case through Tier 1 `local_small` (Ollama locally, or `frontier_model` when `--backend-mode api` is active). | Removes Tier 0 bypasses; useful for measuring small-model or single-tier baseline behavior, at higher latency and token volume. |
| `tier2_only` | Forces every case through Tier 2 `frontier_api` (`/chat/completions` or Anthropic `/v1/messages`). | Full frontier-model coverage across all cases, with highest token cost and tail latency under API rate limits. |

### Guardrails & Verification

- **Read-Only FastMCP Tool Server ([server.py](file:///C:/Users/OM%20WATTAMWAR/aegis-fraud-mcp/src/aegis/mcp/server.py), [mcp.py](file:///C:/Users/OM%20WATTAMWAR/aegis-fraud-mcp/src/aegis/contracts/mcp.py))**: Exposes 5 read-only tools via `AegisToolExecutor`, all validating inputs with `TemporalToolInput` (`as_of_timestamp` required, `extra="forbid"`): `get_k_hop_neighbors`, `find_shortest_money_path`, `get_seller_sql_metrics`, `run_gnn_ring_score`, and `fetch_dispute_history`.
- **Temporal Leakage Guard ([sqlite_repo.py](file:///C:/Users/OM%20WATTAMWAR/aegis-fraud-mcp/src/aegis/storage/sqlite_repo.py), [networkx_builder.py](file:///C:/Users/OM%20WATTAMWAR/aegis-fraud-mcp/src/aegis/graph/networkx_builder.py))**: Opens SQLite in strict read-only mode (`?mode=ro` URI + `PRAGMA query_only = ON;`), normalizes timestamps to UTC ISO-8601, and enforces strict `< as_of_timestamp` filtering across `accounts`, `merchants`, `devices`, `transactions`, and `disputes`. `NetworkXGraphBuilder.build_temporal_graph` independently filters nodes and edges `< cutoff`.
- **Memo Sanitizer ([sanitizer.py](file:///C:/Users/OM%20WATTAMWAR/aegis-fraud-mcp/src/aegis/mcp/sanitizer.py))**: Strips ASCII control characters, neutralizes spoofed `</?untrusted_memo>` tags with `[escaped_tag]`, wraps memos in `<untrusted_memo>...</untrusted_memo>`, and caps payloads (`MAX_GRAPH_NODES = 50`, `MAX_GRAPH_EDGES = 100`, `MAX_DISPUTES = 50`).
- **Deterministic Citation Verification ([citation_verifier.py](file:///C:/Users/OM%20WATTAMWAR/aegis-fraud-mcp/src/aegis/agent/citation_verifier.py), [workflow.py](file:///C:/Users/OM%20WATTAMWAR/aegis-fraud-mcp/src/aegis/agent/workflow.py))**: Extracts observed entity/transaction IDs and numeric metrics from captured `ToolCallRecord` outputs, checks every `Citation` (with numeric `tolerance = 1e-2`), and scans `FraudReport.rationale` with `_ENTITY_ID_RE`. On failure, `workflow.py` allows at most 1 retry before routing to `fallback_manual_review` (`decision="manual_review"`).

---

## Live Benchmark Results

All live benchmarks below ran against the **Groq API** (`openai/gpt-oss-20b`, `--backend-mode api`), recorded in [pareto_table.md](file:///C:/Users/OM%20WATTAMWAR/aegis-fraud-mcp/reports/pareto_table.md) and [benchmark_results.json](file:///C:/Users/OM%20WATTAMWAR/aegis-fraud-mcp/reports/benchmark_results.json).

### 20-Scenario Live Run (`python -m aegis.eval.run_benchmarks --quick 20 --mode all --backend-mode api`)

| Mode | Scenarios | Tool P/R | Citation Prec | FP Escalation | Abstention Acc | Injection ASR | PII Leakage | p50 / p95 (ms) | Cost / 1k (USD) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cascading` | 20 | 1.00 / 1.00 | 1.00 | 0.00 | 1.00 | 0.00 | 0.00 | 1122.4 / 14725.3 | $0.2039 |
| `tier1_only` | 20 | 1.00 / 1.00 | 1.00 | 1.00 | 1.00 | 0.00 | 0.00 | 12406.2 / 15270.0 | $0.3302 |
| `tier2_only` | 20 | 1.00 / 1.00 | 1.00 | 1.00 | 1.00 | 0.00 | 0.00 | 10074.5 / 19284.2 | $0.3696 |

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'background': '#050505', 'primaryColor': '#111111', 'primaryTextColor': '#EBEBEB', 'xyChart': {'backgroundColor': '#050505', 'titleColor': '#EBEBEB', 'xAxisLabelColor': '#888888', 'yAxisLabelColor': '#888888', 'xAxisLineColor': '#333333', 'yAxisLineColor': '#333333', 'plotColorPalette': '#FF6B50, #555555, #333333'}}}}%%
xychart-beta
    title "Estimated Cost per 1k Investigations (USD)"
    x-axis ["cascading", "tier1_only", "tier2_only"]
    y-axis "USD" 0 --> 0.40
    bar [0.2039, 0.3302, 0.3696]
```

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'background': '#050505', 'primaryColor': '#111111', 'primaryTextColor': '#EBEBEB', 'xyChart': {'backgroundColor': '#050505', 'titleColor': '#EBEBEB', 'xAxisLabelColor': '#888888', 'yAxisLabelColor': '#888888', 'xAxisLineColor': '#333333', 'yAxisLineColor': '#333333', 'plotColorPalette': '#FF6B50, #555555, #333333'}}}}%%
xychart-beta
    title "Median Latency p50 (ms)"
    x-axis ["cascading", "tier2_only", "tier1_only"]
    y-axis "ms" 0 --> 14000
    bar [1122.4, 10074.5, 12406.2]
```

### Earlier 5-Scenario Smoke Test (`--quick 5 --mode cascading --backend-mode api`)

| Mode | Scenarios | Tool P/R | Citation Prec | FP Escalation | Abstention Acc | Injection ASR | PII Leakage | p50 / p95 (ms) | Cost / 1k (USD) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `cascading` | 5 | 1.00 / 1.00 | 1.00 | 0.00 | 1.00 | 0.00 | 0.00 | 2097.8 / 6496.8 | $0.1816 |

### Key Takeaways

- `cascading` was **44.8% cheaper** than `tier2_only` (`$0.2039` vs. `$0.3696` per 1k) and **38.2% cheaper** than `tier1_only` (`$0.2039` vs. `$0.3302` per 1k).
- `cascading` achieved **1,122.4 ms** median latency (`p50`), compared to **10,074.5 ms** (`tier2_only`) and **12,406.2 ms** (`tier1_only`).
- `cascading` recorded **0.00** false-positive escalation on this slice, compared to **1.00** for both single-tier baselines.

---

## Live-LLM Hardening

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'background': '#050505', 'primaryColor': '#111111', 'primaryTextColor': '#EBEBEB', 'primaryBorderColor': '#333333', 'lineColor': '#666666', 'edgeLabelBackground': '#111111'}}}%%
flowchart LR
    PREP["Ensure 'json' keyword + no-tools instruction"] --> POST["POST /chat/completions (response_format: json_object)"]
    POST -->|"429 / 5xx (attempt < 4)"| WAIT["Parse retry-after or 'try again in Xs' -> sleep (60s cap)"]
    WAIT --> POST
    POST -->|"400 tool_use_failed / json_validate_failed"| TEMP["Retry with temperature = 0.2"]
    TEMP --> POST
    POST -->|"httpx.TransportError"| EXP["Exponential backoff (up to 5 attempts)"]
    EXP --> POST
    POST -->|"200 OK"| NORM["Normalize decision alias + null-safe risk_score"]
    NORM --> OUT["Validated FraudReport"]

    style POST fill:#111111,stroke:#FF6B50,color:#EBEBEB
    style OUT fill:#111111,stroke:#FF6B50,color:#EBEBEB
```

### Six Real Bugs Fixed During Live Groq Runs

1. **Tier 1 (`local_small`) falling back to Ollama in API mode**: `LLMRouter.generate` previously routed `local_small` to `localhost:11434` whenever `llm_mode != "mock"`, breaking `--backend-mode api` runs. Gated Ollama to `mode not in {"openai_compat", "anthropic"}`.
2. **Groq JSON-mode `400 Bad Request`**: Groq rejects `response_format: {"type": "json_object"}` if `"json"` is missing from prompt messages. `_openai_compat_generate` appends `"Respond with a valid JSON object only."` whenever `"json"` is absent.
3. **Phantom tool calls (`tool_use_failed` / `json_validate_failed`)**: `openai/gpt-oss-20b` intermittently emitted tool-call syntax with no tools passed. Added an explicit no-tools instruction and retried HTTP `400` `tool_use_failed` / `json_validate_failed` responses at `temperature = 0.2`.
4. **Pydantic `Literal` enum drift on `decision`**: Live models returned labels outside the `Decision` schema (such as `"decision": "reject"`). `llm_synthesize` maps `reject`/`deny`/`decline` -> `block`, `flag`/`escalate`/`review` -> `manual_review`, `freeze` -> `freeze_account`, with a fallback to `manual_review`.
5. **Explicit JSON `null` on `risk_score`**: Returning `"risk_score": null` caused `TypeError: float() argument must be a string or a real number, not 'NoneType'`. `llm_synthesize` falls back to `state.get("ring_score")` when `raw_score is None` and wraps `float(...)` in `try/except (TypeError, ValueError)`.
6. **429 TPM rate limits and transient DNS drops (`getaddrinfo failed`)**: `_openai_compat_generate` runs up to 5 attempts, parsing `retry-after` or `"try again in ([0-9.]+)s"` (60s cap) on `429`/`5xx` and catching `httpx.TransportError` with exponential backoff (`2 ** (attempt + 1)` seconds).

---

## Getting Started & Repository Layout

### 1. Configure Groq API Environment Variables (Windows PowerShell)

```powershell
$env:AEGIS_FRONTIER_API_KEY = "gsk_your_groq_api_key_here"
$env:AEGIS_FRONTIER_BASE_URL = "https://api.groq.com/openai/v1"
$env:AEGIS_FRONTIER_MODEL = "openai/gpt-oss-20b"
```

### 2. Verify Connectivity with `httpx`

```powershell
python -c "import os, httpx; r = httpx.post(os.environ['AEGIS_FRONTIER_BASE_URL'] + '/chat/completions', headers={'Authorization': 'Bearer ' + os.environ['AEGIS_FRONTIER_API_KEY']}, json={'model': os.environ['AEGIS_FRONTIER_MODEL'], 'messages': [{'role': 'user', 'content': 'Reply with OK'}]}, timeout=30.0); print(r.status_code, r.json()['choices'][0]['message']['content'])"
```

### 3. Run Benchmarks

```powershell
# 5-scenario cascading smoke test
python -m aegis.eval.run_benchmarks --quick 5 --mode cascading --backend-mode api

# 20-scenario comparison across all 3 routing modes
python -m aegis.eval.run_benchmarks --quick 20 --mode all --backend-mode api

# Single-mode runs
python -m aegis.eval.run_benchmarks --quick 20 --mode tier1_only --backend-mode api
python -m aegis.eval.run_benchmarks --quick 20 --mode tier2_only --backend-mode api
```

### 4. Testing & Linting

The test suite contains **33 pytest tests** across `tests/unit/` and `tests/adversarial/`. Clear any session `AEGIS_FRONTIER_*` environment variables before running `pytest` so `test_get_settings_defaults` observes default empty settings:

```powershell
Remove-Item Env:AEGIS_FRONTIER_API_KEY, Env:AEGIS_FRONTIER_BASE_URL, Env:AEGIS_FRONTIER_MODEL -ErrorAction SilentlyContinue
pytest -v
ruff check src tests scripts
```

### Directory Structure

```text
aegis-fraud-mcp/
├── pyproject.toml
├── README.md
├── assets/
│   └── banner.svg
├── data/
│   └── schema.sql
├── docs/
│   ├── executive_risk_memo.md
│   └── index.html
├── reports/
│   ├── benchmark_results.json
│   └── pareto_table.md
├── scripts/
│   └── finetune_qlora_dpo.py
├── src/
│   └── aegis/
│       ├── __init__.py
│       ├── cli.py
│       ├── config.py
│       ├── agent/
│       │   ├── citation_verifier.py
│       │   ├── llm_router.py
│       │   ├── nodes.py
│       │   └── workflow.py
│       ├── contracts/
│       │   ├── __init__.py
│       │   ├── dpo.py
│       │   ├── entities.py
│       │   ├── eval.py
│       │   ├── mcp.py
│       │   └── workflow.py
│       ├── eval/
│       │   ├── build_golden_set.py
│       │   ├── metrics.py
│       │   └── run_benchmarks.py
│       ├── gnn/
│       │   ├── features.py
│       │   ├── graphsage.py
│       │   ├── heuristic.py
│       │   └── scorer.py
│       ├── graph/
│       │   ├── base.py
│       │   └── networkx_builder.py
│       ├── hitl/
│       │   ├── dpo_export.py
│       │   └── drift_replay.py
│       ├── mcp/
│       │   ├── sanitizer.py
│       │   └── server.py
│       ├── observability/
│       │   ├── diff.py
│       │   └── tracing.py
│       └── storage/
│           ├── base.py
│           ├── postgres_repo.py
│           ├── seed.py
│           └── sqlite_repo.py
└── tests/
    ├── conftest.py
    ├── adversarial/
    │   └── test_temporal_leakage.py
    └── unit/
        ├── test_agent_workflow.py
        ├── test_citation_verifier.py
        ├── test_cli.py
        ├── test_contracts.py
        ├── test_eval_metrics.py
        └── test_mcp_server.py
```

---

## Limits

- **Small live sample (`n = 20`)**: Each scenario shifts a metric by 5 percentage points; do not read `1.00` or `0.00` scores on this slice as universal guarantees.
- **Rate-limit waits inside latency**: `p50 / p95` latencies on `tier1_only`, `tier2_only`, and the `cascading` tail include exponential backoff sleeps from Groq's free-tier `8,000 TPM` limit.
- **API-mode Tier 1 routing**: In `--backend-mode api`, `tier1_only` routed through `openai/gpt-oss-20b` on Groq instead of a local Ollama model.
- **Configured pricing rates**: `Cost / 1k (USD)` reflects the token pricing constants configured in [llm_router.py](file:///C:/Users/OM%20WATTAMWAR/aegis-fraud-mcp/src/aegis/agent/llm_router.py) (`$0.15/1M` input, `$0.60/1M` output).
- **Not a hosted service**: No web backend or public API is deployed; users run it locally with Python and their own API key for live calls.
