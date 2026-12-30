# Executive Risk Memo: `aegis-fraud-mcp`

## 1. Executive Summary
`aegis-fraud-mcp` is an autonomous multi-agent fraud-ring and seller-risk investigation platform designed to detect coordinated financial crime (circular layering, shared-VPN device rings, and merchant bust-outs) while maintaining **zero temporal data leakage**, **read-only data access**, and **deterministic policy-as-code verification** before any enforcement decision is emitted.

---

## 2. Core Risk Controls & Guardrails

### 2.1 Zero Temporal Data Leakage
- **Relational SQL (`src/aegis/storage/sqlite_repo.py`)**: Every query requires `as_of_timestamp` and filters strictly with `< ?` (`created_at < as_of_timestamp`, `onboarded_at < as_of_timestamp`, `first_seen < as_of_timestamp`, `timestamp < as_of_timestamp`, `dispute_date < as_of_timestamp`). Window functions using `ROWS BETWEEN ... AND CURRENT ROW` are prohibited.
- **Temporal Graph & GNN (`src/aegis/graph/networkx_builder.py`, `src/aegis/gnn/scorer.py`)**: Graph nodes and edges are materialized strictly prior to `as_of_timestamp`, ensuring point-in-time reproducibility for backtesting and `drift-replay`.

### 2.2 Read-Only FastMCP Server & Prompt-Injection Isolation
- **Read-Only Enforcement**: SQLite connections open with `?mode=ro` and `PRAGMA query_only = ON`. All queries use parameterized `?` bindings.
- **Input Validation & Bounding**: All 5 FastMCP tools (`get_k_hop_neighbors`, `find_shortest_money_path`, `get_seller_sql_metrics`, `run_gnn_ring_score`, `fetch_dispute_history`) validate inputs via Pydantic v2 `TemporalToolInput` (`as_of_timestamp: datetime`, `extra="forbid"`) and enforce row/node caps (`MAX_GRAPH_NODES=50`, `MAX_GRAPH_EDGES=100`, `MAX_DISPUTES=50`).
- **Untrusted Memo Delimiting**: `transactions.memo` strings are stripped of control characters, escaped against tag spoofing, and wrapped in `<untrusted_memo>...</untrusted_memo>` delimiters before entering any LLM prompt.

### 2.3 Policy-as-Code Citation Verifier
- Every investigation report—whether Tier 0, Tier 1, or Tier 2—passes unconditionally through `CitationVerifier` (`src/aegis/agent/citation_verifier.py`).
- Every cited `txn_id`, `account_id`, `merchant_id`, and numeric metric (tolerance `1e-2`) is cross-checked against the exact MCP tool outputs captured in that run.
- On mismatch, the workflow allows **at most 1 retry** with structured `missing_ids` and `metric_mismatches` feedback; on a second failure, it forces `decision = "manual_review"`.

---

## 3. Cost-Aware 3-Tier Cascading Triage
| Tier | Routing Condition | Model / Engine | Cost Profile |
| --- | --- | --- | --- |
| **Tier 0 (`deterministic`)** | `ring_score > 0.95` + hard rule hits (`freeze_account`), OR `ring_score < 0.15` & `amount < $10k` (`approve`) | Pure Python + GraphSAGE/Heuristic | **$0.00 / case** |
| **Tier 1 (`local_small`)** | Standard suspicious cases | Local 8B (Ollama / QLoRA DPO) | **$0.00 API token cost** |
| **Tier 2 (`frontier_api`)** | `transaction_amount >= $10,000` OR ambiguous band `[0.45, 0.65]` | OpenAI-compatible / Anthropic | Pay-per-token |

---

## 4. Continuous Improvement & Auditability
- **OpenTelemetry JSONL Tracing**: Every node and MCP tool call emits spans to `traces/<run_id>/<case_id>.jsonl`, enabling side-by-side `aegis diff` comparisons across routing modes.
- **HITL DPO Feedback Loop**: Analysts review escalated cases with `aegis review`, appending `{prompt, chosen, rejected}` preference pairs to `data/dpo_feedback/preferences.jsonl` for 4-bit QLoRA DPO fine-tuning (`scripts/finetune_qlora_dpo.py`).
