# SUPPLYGUARD AI — Local Troubleshooting

## `JWT_SECRET_KEY is missing or shorter than 32 characters`
- Ensure `backend/.env` exists (copy from `backend/.env.example`).
- Generate a random secret in WSL and paste it as `JWT_SECRET_KEY=<value>`:
  ```bash
  cd /mnt/c/Users/darahas/.gemini/antigravity/scratch/SUPPLYGUARD-AI/backend
  source .venv-linux/bin/activate
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```

## Port 8000 or 5173 is already in use
- Stop a previous SUPPLYGUARD session with `.\scripts\stop-local.ps1`.
- If a process was started manually outside `start-local.ps1`, inspect it in WSL:
  ```bash
  ps -ef | grep -E 'uvicorn|vite' | grep -v grep
  ```
  and stop only that specific PID.

## `backend/.venv-linux/bin/python` missing
- Recreate the WSL Python virtual environment:
  ```bash
  cd /mnt/c/Users/darahas/.gemini/antigravity/scratch/SUPPLYGUARD-AI/backend
  python3 -m venv .venv-linux
  source .venv-linux/bin/activate
  pip install -r requirements.txt
  ```

## AI Assistant returns HTTP 503
- `GEMINI_API_KEY` is intentionally empty by default. The assistant fails safely instead of fabricating responses.
- Add your own key to `backend/.env` and restart with `.\scripts\stop-local.ps1` then `.\scripts\start-local.ps1`.

## CORS / Cookie / CSRF errors on `http://localhost:5173`
- Make sure you access the frontend via `http://localhost:5173` (matching `CORS_ORIGINS` and `VITE_API_BASE_URL=http://localhost:8000` so cookies stay same-site on `localhost`).
- Confirm `COOKIE_SECURE=false` in `backend/.env` for local HTTP.
- If you cleared browser cookies, refresh the page and sign in again.

## Vite shows stale files on Windows `/mnt/c/`
- `frontend/vite.config.ts` already enables `server.watch.usePolling = true`. If needed, stop and restart via `.\scripts\stop-local.ps1` and `.\scripts\start-local.ps1`.

## Database migration issues
- Never delete `backend/data/db/supplyguard.db` unless you explicitly intend to lose local history.
- Check current revision inside WSL:
  ```bash
  cd /mnt/c/Users/darahas/.gemini/antigravity/scratch/SUPPLYGUARD-AI/backend
  source .venv-linux/bin/activate
  alembic current
  alembic upgrade head
  ```

## Startup failed — where are the logs?
- Check `.runtime/backend.log` and `.runtime/frontend.log`.
