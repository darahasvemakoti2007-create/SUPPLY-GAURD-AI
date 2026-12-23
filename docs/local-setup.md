# SUPPLYGUARD AI — Local Setup & Runtime Guide

SUPPLYGUARD AI runs **locally only** on Windows using **WSL Ubuntu 24.04**. No cloud deployment, Docker, or Kubernetes is required.

## Local URLs

| Service | URL |
|---|---|
| Frontend (Vite + React) | `http://localhost:5173` |
| Backend API (FastAPI) | `http://localhost:8000` |
| API Health Check | `http://localhost:8000/api/v1/health` |

## Prerequisites

- Windows 10/11 with **WSL2** and **Ubuntu 24.04**
- Inside WSL Ubuntu:
  - Python `3.12+` with `backend/.venv-linux`
  - Node.js `22+` and `pnpm` `10+`
- PowerShell 5.1+ on Windows

## First-Time Setup

Run these commands once from WSL Ubuntu inside `/mnt/c/Users/darahas/.gemini/antigravity/scratch/SUPPLYGUARD-AI`:

```bash
# 1. Backend virtual environment & dependencies
cd backend
python3 -m venv .venv-linux
source .venv-linux/bin/activate
pip install -r requirements.txt

# 2. Frontend dependencies
cd ../frontend
pnpm install
```

### Configure `backend/.env`

```powershell
Copy-Item backend\.env.example backend\.env
```

Generate a strong random `JWT_SECRET_KEY` (minimum 32 characters) and paste it into `backend/.env`:

```powershell
wsl -e bash -c "cd /mnt/c/Users/darahas/.gemini/antigravity/scratch/SUPPLYGUARD-AI/backend && source .venv-linux/bin/activate && python -c 'import secrets; print(secrets.token_urlsafe(48))'"
```

See [environment-variables.md](file:///c:/Users/darahas/.gemini/antigravity/scratch/SUPPLYGUARD-AI/docs/environment-variables.md) for all variables.

## One-Command Start & Stop

From Windows PowerShell at the project root:

```powershell
# Start backend + frontend (runs checks + Alembic migrations automatically)
.\scripts\start-local.ps1

# Stop only the processes launched by start-local.ps1
.\scripts\stop-local.ps1
```

Logs and tracked PID files are written to the gitignored `.runtime/` folder:
- `.runtime/backend.log` / `.runtime/backend.pid`
- `.runtime/frontend.log` / `.runtime/frontend.pid`

## Bootstrap First Admin Account (Optional)

Public `/register` always assigns the `ANALYST` role. To create or promote an `ADMIN` account locally:

```bash
cd /mnt/c/Users/darahas/.gemini/antigravity/scratch/SUPPLYGUARD-AI/backend
source .venv-linux/bin/activate
python -m app.core.bootstrap_admin --email admin@example.com
```

## SQLite Database Location, Backup & Restore

- **Path:** `backend/data/db/supplyguard.db` (gitignored, persistent across restarts)
- **Migrations:** Alembic (`backend/alembic/versions/`), executed automatically on startup by `alembic upgrade head`. Never deletes or overwrites existing records.

### Backup

Stop services first (`.\scripts\stop-local.ps1`), then copy the file:

```powershell
Copy-Item backend\data\db\supplyguard.db "backend\data\db\supplyguard-backup-$(Get-Date -Format yyyyMMdd-HHmmss).db"
```

### Restore

Stop services first, then copy the backup back:

```powershell
Copy-Item backend\data\db\supplyguard-backup-YYYYMMDD-HHMMSS.db backend\data\db\supplyguard.db -Force
```

## Running Tests Locally

```bash
# Backend pytest suite (WSL)
cd /mnt/c/Users/darahas/.gemini/antigravity/scratch/SUPPLYGUARD-AI/backend
source .venv-linux/bin/activate
python -m pytest -v

# Frontend typecheck & production build (WSL)
cd /mnt/c/Users/darahas/.gemini/antigravity/scratch/SUPPLYGUARD-AI/frontend
pnpm typecheck && pnpm build
```
