# SUPPLYGUARD AI

**AI-Powered Supply Chain Risk Intelligence & Resilience Platform**

## Purpose

SUPPLYGUARD AI is a hackathon project focused on helping teams understand, monitor, and simulate supply chain risks. It combines structured data processing, machine learning risk prediction, network analysis, and cascading failure simulation behind a unified FastAPI backend and React frontend.

> **Important Notice on Data & Results**
> - This project uses **synthetic datasets** and **relevant public datasets**.
> - All synthetic data and simulated outputs will be **clearly labeled** as such throughout the codebase, API responses, and UI.
> - No fabricated real-world statistics or unverified model accuracy claims are permitted.

## Nine Confirmed Project Features

> *Note: The exact titles/scope of the nine confirmed hackathon features were not listed in the initial setup prompt. The slots below are aligned with the planned platform components and should be updated if the team's finalized feature list differs.*

1. **Supply Chain Data Ingestion & Processing** — Clean and organize public and synthetic supply chain datasets across raw, processed, and synthetic layers.
2. **ML Risk Prediction Engine** — Predict supply chain disruption and risk indicators using reproducible machine learning workflows (metrics reported only from actual evaluation runs).
3. **Supply Chain Network Mapping & Analysis** — Model suppliers, facilities, routes, and dependencies as a graph to inspect structure, criticality, and single points of failure.
4. **Cascading Failure Simulation** — Simulate how disruptions propagate across connected nodes in the supply chain (clearly labeled as simulated results).
5. **Risk Intelligence API** — Serve risk scores, network views, and simulation outputs through a versioned FastAPI backend governed by a shared API contract.
6. **Interactive Frontend Dashboard** — Provide a React web interface for exploring risk intelligence, network graphs, and simulation scenarios.
7. **Persistent Storage Layer** — Store processed entities, risk snapshots, and simulation metadata locally in SQLite.
8. **Synthetic Data Transparency** — Explicitly distinguish synthetic inputs and simulated outcomes from public reference datasets.
9. **Resilience & Scenario Comparison** — Compare baseline and disrupted supply chain states to highlight resilience gaps and mitigation opportunities.

## Technology Stack

- **Frontend:** React (separate `frontend/` directory)
- **Backend:** FastAPI / Python (separate `backend/` directory)
- **Data Processing:** Python data pipeline organized under `backend/data/` (`raw/`, `processed/`, `synthetic/`)
- **Machine Learning:** Python ML modules under `backend/ml/`
- **Network Analysis & Simulation:** Python graph/simulation modules under `backend/simulations/`
- **Storage:** SQLite (local relational database)
- **Documentation & Contract:** Markdown (`README.md`, `docs/architecture.md`, `docs/api-contract.md`)

## Team Responsibilities

| Role | Owner | Scope |
| --- | --- | --- |
| Frontend Development | **Codex** | React UI, visualizations, API client integration |
| Backend, Data, ML & Simulation | **Antigravity** | FastAPI backend, data pipelines, ML engine, network analysis, simulations, SQLite storage |
| Architecture & Guidance | **ChatGPT** | Architecture, planning, code review, integration guidance |

## Development Workflow

1. **Workspace Setup (Complete):** Shared directory structure and initial documentation are created; no dependencies installed and no application code generated yet.
2. **API Contract Agreement:** Define and agree on endpoints, query parameters, and request/response schemas in [docs/api-contract.md](docs/api-contract.md) before implementation.
3. **Backend & Data Foundation (Antigravity):** Set up Python dependencies in `backend/requirements.txt`, implement data ingestion/processing, SQLite storage, ML engine, network analysis, and cascading failure simulation.
4. **Frontend Implementation (Codex):** Build the React interface in `frontend/` against the agreed API contract.
5. **Integration & Verification:** Connect frontend and backend, confirm synthetic/simulated data labels are visible end-to-end, and review code with ChatGPT.
6. **Demo Preparation:** Validate flows end-to-end using only reproducible, honestly labeled public/synthetic data and actual model/simulation outputs.

## Project Structure

```text
SUPPLYGUARD-AI/
├── frontend/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── services/
│   │   └── main.py
│   ├── data/
│   │   ├── raw/
│   │   ├── processed/
│   │   └── synthetic/
│   ├── ml/
│   ├── simulations/
│   └── requirements.txt
├── docs/
│   ├── architecture.md
│   └── api-contract.md
└── README.md
```

