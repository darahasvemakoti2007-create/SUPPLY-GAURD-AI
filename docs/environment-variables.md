# SUPPLYGUARD AI — Environment Variables

Real `.env` files are gitignored (`.gitignore` allows only `.env.example`). Never commit secrets or API keys.

## Backend (`backend/.env`)

Copy from `backend/.env.example`:

| Variable | Required | Default | Description |
|---|---|---|---|
| `APP_ENV` | No | `development` | Runtime mode (`development`, `staging`, `production`). |
| `CORS_ORIGINS` | No | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated allowed frontend origins for CORS with credentials. |
| `DATA_DIR` | No | `data/synthetic` | Synthetic CSV directory (relative to `backend/` or absolute). |
| `MODEL_DIR` | No | `ml` | Directory containing `risk_model.joblib` and `model_metadata.json`. |
| `DATABASE_URL` | No | `sqlite:///data/db/supplyguard.db` | SQLAlchemy database URL. Relative `sqlite:///` paths resolve under `backend/`. |
| `GEMINI_API_KEY` | Optional | *(empty)* | Google Gemini API key. When empty, `/api/v1/assistant/chat` returns HTTP `503`. |
| `GEMINI_MODEL` | No | `gemini-2.5-flash` | Gemini model name used by the assistant service. |
| `GEMINI_TIMEOUT_SECONDS` | No | `30` | Request timeout for Gemini calls. |
| `JWT_SECRET_KEY` | **Yes** | *(empty)* | Signing key for HS256 access tokens. Must be at least 32 characters; never hardcoded. |
| `JWT_ACCESS_EXPIRE_MINUTES` | No | `15` | Lifetime of short-lived in-memory access JWTs. |
| `JWT_REFRESH_EXPIRE_DAYS` | No | `7` | Lifetime of the `HttpOnly` rotating refresh token cookie (`sg_refresh`). |
| `COOKIE_SECURE` | No | `false` (`true` if `APP_ENV=production`) | Set `false` for local HTTP (`localhost`); must be `true` behind HTTPS. |
| `AUTH_RATE_LIMIT_MAX` | No | `15` | Max requests per auth endpoint per IP inside the sliding window. |
| `AUTH_RATE_LIMIT_WINDOW_SECONDS` | No | `60` | Sliding window duration (seconds) for auth rate limiting. |

## Frontend (`frontend/.env`)

Copy from `frontend/.env.example` (optional for default local URLs):

| Variable | Required | Default | Description |
|---|---|---|---|
| `VITE_API_BASE_URL` | No | `http://localhost:8000` | Base URL for FastAPI backend calls (never put secrets in `VITE_*` variables). |
