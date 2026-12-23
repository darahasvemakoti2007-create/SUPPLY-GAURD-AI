# SUPPLYGUARD AI — System Architecture

> **Status:** Initial architecture overview (pre-implementation). No application code or dependencies have been installed yet.

## High-Level Overview

SUPPLYGUARD AI separates the user interface (`frontend/`) from the API, data, ML, and simulation logic (`backend/`) within a shared workspace. Both sides communicate over HTTP/JSON using endpoints and schemas defined in [api-contract.md](api-contract.md).

```text
React Frontend (frontend/)
        │
        │  HTTP / JSON (per docs/api-contract.md)
        ▼
FastAPI Backend (backend/app/)
  ├── API Layer (app/api/)
  ├── Core Config & Utilities (app/core/)
  ├── Data & Domain Models (app/models/)
  └── Service Layer (app/services/)
        ├── Data Processing Layer (backend/data/)
        ├── ML Prediction Engine (backend/ml/)
        ├── Network Analysis Engine (backend/simulations/)
        ├── Cascading Failure Simulation (backend/simulations/)
        └── SQLite Storage
```

## Components

### 1. React Frontend (`frontend/`)
- Owned by **Codex**.
- Provides the interactive UI for viewing supply chain risk intelligence, inspecting network structure, running/viewing disruption simulations, and comparing scenarios.
- Must clearly label any synthetic data and simulated outputs returned by the backend.
- Communicates exclusively with the FastAPI backend via the agreed API contract.

### 2. FastAPI Backend (`backend/app/`)
- Owned by **Antigravity**.
- Entry point: `backend/app/main.py` (currently an empty placeholder).
- Organized into:
  - `app/api/`: Route definitions and request/response handling.
  - `app/core/`: Configuration, settings, and shared backend utilities.
  - `app/models/`: Request/response schemas and persistence models.
  - `app/services/`: Business logic coordinating data access, ML inference, network analysis, and simulations.

### 3. Data Processing Layer (`backend/data/`)
- Manages datasets across three clear stages:
  - `data/raw/`: Unmodified public source datasets.
  - `data/processed/`: Cleaned, normalized, and feature-ready datasets.
  - `data/synthetic/`: Clearly labeled synthetic supply chain datasets generated for modeling and simulation.
- Preserves provenance so downstream API responses and UI views can distinguish public vs. synthetic data.

### 4. ML Prediction Engine (`backend/ml/`)
- Houses feature preparation, training, evaluation, and inference logic for supply chain risk prediction.
- All metrics and evaluation outputs must come from actual reproducible runs on the project's public/synthetic datasets—no fabricated statistics or accuracy claims.

### 5. Network Analysis Engine (`backend/simulations/`)
- Models supply chain entities (e.g., suppliers, facilities, distributors, routes) and dependencies as a graph.
- Computes structural insights such as connectivity, dependency paths, bottlenecks, and critical nodes.

### 6. Cascading Failure Simulation (`backend/simulations/`)
- Simulates disruption propagation across the supply chain graph when one or more nodes or links are impacted.
- Produces traceable, **explicitly labeled simulated results** showing affected downstream entities and scenario comparisons.

### 7. SQLite Storage
- Local relational database storing processed supply chain records, node/edge metadata, risk predictions, and simulation runs/results.
- Keeps local hackathon setup lightweight and self-contained without requiring external database infrastructure.

### 8. Frontend/Backend Integration
- Governed by [api-contract.md](api-contract.md), which will be finalized before implementation begins.
- Both teams work from the same contract so `frontend/` (Codex) and `backend/` (Antigravity) can develop in parallel with minimal friction.
- Architecture, planning, code review, and integration guidance are supported by **ChatGPT**.

## Constraints & Principles

- Keep `frontend/` and `backend/` cleanly separated inside the shared `SUPPLYGUARD-AI/` workspace.
- Clearly tag synthetic datasets and simulated results in storage, API payloads, and UI rendering.
- Never fabricate real-world statistics or unverified model performance metrics.
