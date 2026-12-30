# aegis-fraud-mcp

Autonomous multi-agent fraud ring and seller-risk investigator combining leak-free temporal SQL features, Graph ML (2-layer PyTorch Geometric GraphSAGE with deterministic centrality/rule fallback), a read-only FastMCP server, a LangGraph 3-tier cost-aware cascading triage workflow, deterministic Policy-as-Code citation verification, OpenTelemetry JSONL tracing, HITL DPO preference export, and a 150-scenario adversarial evaluation harness.

## Installation

```bash
pip install -e ".[dev]"
# Optional extras:
# pip install -e ".[gnn]"      # PyTorch + PyTorch Geometric GraphSAGE
# pip install -e ".[postgres]" # PostgreSQL 16 adapter
# pip install -e ".[neo4j]"    # Neo4j adapter
```

## Quickstart & CLI

```bash
# Run test suite
pytest -v

# Investigate an entity at a point-in-time cutoff
python -m aegis.cli investigate --entity-id merch_bustout_001 --as-of 2026-06-01T12:00:00+00:00 --mode cascading --backend-mode mock

# Compare two OpenTelemetry JSONL traces side-by-side
python -m aegis.cli diff --trace-a traces/run_a/case_1.jsonl --trace-b traces/run_b/case_1.jsonl

# Record HITL analyst feedback as a DPO preference pair
python -m aegis.cli review --case-id case_1 --trace traces/run_a/case_1.jsonl --non-interactive --action approve

# Replay an entity across multiple as_of_timestamp cutoffs
python -m aegis.cli drift-replay --entity-id merch_bustout_001 --timestamps 2026-05-01T12:00:00+00:00,2026-06-01T12:00:00+00:00

# Run the 150-scenario benchmark & generate Pareto table
python -m aegis.eval.run_benchmarks --mode all --backend-mode mock --quick 20
```

## Documentation
- [Executive Risk Memo](docs/executive_risk_memo.md)
- [QLoRA DPO Fine-Tuning Script](scripts/finetune_qlora_dpo.py)
