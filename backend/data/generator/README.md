# SUPPLYGUARD AI — Synthetic Dataset Generator

Deterministic Python standard-library pipeline that generates all **11 synthetic supply-chain datasets** specified in [docs/dataset-schema.md](../../../docs/dataset-schema.md) and runs **14 automated validation checks**.

> **Notice:** All generated datasets are **100% synthetic** (`data_origin = "synthetic"`, `is_synthetic = true`). They do **not** represent real companies, facilities, or real-world statistics.

## Regenerate Datasets

From the workspace root (`SUPPLYGUARD-AI/`):

```powershell
python backend/data/generator/generate.py --seed 42
```

No external packages are required to generate or validate the CSVs (uses Python stdlib). If `networkx` is installed, validation check #7/#8 automatically cross-checks the generated graph using `nx.MultiDiGraph()`.

## Pipeline Modules

- `config.py` — Seed, paths, controlled vocabularies, quarter calendar, exact CSV column orders, and ML feature/leakage lists.
- `network_builder.py` — Builds `locations`, `components`, `suppliers`, `manufacturers`, `products`, `supply_dependencies`, `product_bom`, and `alternative_suppliers`.
- `panel_builder.py` — Builds `disruption_events`, `risk_indicators_history` (12 quarters), and `supplier_risk_labels` (11 future-aligned forecast pairs; `2026-Q4` left unlabeled for forward inference).
- `validate.py` — Runs all 14 schema, FK, MultiDiGraph, DAG, temporal alignment, class-balance, anti-triviality AUC, leakage, and SHA-256 reproducibility checks.
- `generate.py` — Main CLI entrypoint.
