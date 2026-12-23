# SUPPLYGUARD AI — Implementation Roadmap

> **Local-only execution**: Windows + WSL Ubuntu 24.04 · Python 3.12 · Node.js 22 · pnpm · SQLite (`supplyguard.db`).
> **Data honesty**: Existing datasets and trained ML model are **100% synthetic** (`data_origin = "synthetic"`, `is_synthetic = true`).

---

## Existing Platform Baseline (Preserved)

| Phase | Module / Capability | Status |
|---|---|---|
| P0–P4 | Executive Desk, Supply Topology (NetworkX + Cytoscape), Risk Exposure (Scikit-learn), Stress Testing (Cascading Failure Simulator), Backup Sourcing, Global Footprint (Leaflet), Strategy Copilot (Gemini), PDF Reports (ReportLab) | COMPLETE |
| P5 | JWT + Argon2id Auth, Refresh-Token Rotation, Double-Submit CSRF, RBAC (`ADMIN` / `ANALYST` / `VIEWER`), strict `owner_user_id` isolation, SQLite persistence | COMPLETE |
| P6–P7 | Global Cinematic Graphite & Gold 3D Visual Redesign, Command Palette (`Ctrl+K`), Light/Dark Mode | COMPLETE |

---

## Enterprise Extension Phases (Sequential)

| Phase | Feature | Backend | Frontend | Tests | Status |
|---|---|---|---|---|---|
| **P8** | Supplier Intelligence 360 | `supplier_intelligence_service.py`, `api/suppliers.py`, batch helper in `ml_service.py` | `/suppliers/directory`, `/suppliers/:supplierId` | `test_supplier_intelligence.py` (5 passed) | **COMPLETE** |
| **P9** | Data Import & Validation Center | Dataset import/version/validation models & migration, CSV/XLSX parser & schema validator, isolation | `/data-import`, `/data-import/:importId` | Planned | PENDING |
| **P10** | Supplier Performance Analytics | Performance record model/schema, transparent operational scorecards, trends, comparisons | `/performance` | Planned | PENDING |
| **P11** | Predictive Early Warning System | Configurable threshold alert engine, alert persistence & lifecycle | `/early-warning` | Planned | PENDING |
| **P12** | Advanced Explainable AI | Global/local explanations, confusion matrix, calibration curve, temporal splits, model metadata history | `/explainability` | Planned | PENDING |
| **P13** | What-If Scenario Planning | Named scenario plans/executions wrapping existing `simulation_service.py` | `/scenarios`, `/scenarios/:scenarioId` | Planned | PENDING |
| **P14** | Risk Mitigation & Action Center | Mitigation tasks, comments, statuses, deadlines, RBAC dashboard | `/mitigation` | Planned | PENDING |
| **P15** | Financial Impact Estimator | Configurable assumptions, transparent loss/recovery formulas, sensitivity & reporting | `/financial-impact` | Planned | PENDING |
| **P16** | External Disruption Intelligence | Validated event records, provenance, geographic/network impact mapping | `/disruptions` | Planned | PENDING |
| **P17** | Audit & Governance Center | Immutable append-only audit log across auth, imports, simulations, tasks, reports | `/audit` | Planned | PENDING |

---

## Route Preservation Policy

All existing routes remain intact and unchanged:
- `/` — Executive Desk
- `/network` — Supply Topology
- `/risk` — Risk Exposure
- `/simulation` — Stress Testing
- `/suppliers` — Backup Sourcing (`AlternativeSuppliers`)
- `/suppliers/directory` — Supplier Intelligence 360 Directory (**P8**)
- `/suppliers/:supplierId` — Supplier Intelligence 360 Profile (**P8**)
- `/geographic` — Global Footprint
- `/assistant` — Strategy Copilot
- `/settings` — Preferences
- `/admin/users` — User Management (Admin only)
- `/login`, `/register` — Authentication
