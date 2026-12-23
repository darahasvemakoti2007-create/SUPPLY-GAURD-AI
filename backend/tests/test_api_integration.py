"""End-to-end HTTP integration tests across all SUPPLYGUARD AI routers.

Uses an isolated temporary SQLite database and mocked Gemini behavior — never
touches the dev DB or makes paid external API calls.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import anyio
from alembic import command
from alembic.config import Config

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.security import auth_rate_limiter  # noqa: E402
from app.db.database import configure_database  # noqa: E402
from app.main import app  # noqa: E402

TEST_JWT_SECRET = "test-only-jwt-secret-key-at-least-32-chars-long"


async def _call(
    method: str,
    path: str,
    query: str = "",
    payload: dict | None = None,
    token: str | None = None,
) -> tuple[int, dict[str, str], bytes]:
    status_code = 500
    headers: dict[str, str] = {}
    chunks: list[bytes] = []
    raw = json.dumps(payload).encode("utf-8") if payload is not None else b""
    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": raw, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(msg):
        nonlocal status_code
        if msg["type"] == "http.response.start":
            status_code = msg["status"]
            headers.update({k.decode("latin-1").lower(): v.decode("latin-1") for k, v in msg.get("headers", [])})
        elif msg["type"] == "http.response.body":
            chunks.append(msg.get("body", b""))

    req_headers = [(b"host", b"testserver")]
    if token:
        req_headers.append((b"authorization", f"Bearer {token}".encode("ascii")))
    if payload is not None:
        req_headers += [(b"content-type", b"application/json"), (b"content-length", str(len(raw)).encode("ascii"))]

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": query.encode("ascii"),
        "headers": req_headers,
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
    }
    await app(scope, receive, send)
    return status_code, headers, b"".join(chunks)


class TestApiIntegration(unittest.TestCase):
    def test_all_core_and_persisted_modules_end_to_end(self) -> None:
        async def run() -> None:
            auth_rate_limiter.reset()
            with tempfile.TemporaryDirectory(prefix="supplyguard_api_int_") as tmp:
                url = f"sqlite:///{(Path(tmp) / 'int.db').as_posix()}"
                cfg = Config(str(BACKEND_DIR / "alembic.ini"))
                cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
                cfg.cmd_opts = type("O", (), {"x": [f"db_url={url}"]})()
                command.upgrade(cfg, "head")
                eng = configure_database(url)
                fake_sec = SimpleNamespace(
                    jwt_secret_key=TEST_JWT_SECRET,
                    jwt_access_expire_minutes=15,
                    jwt_refresh_expire_days=7,
                    cookie_secure=False,
                    auth_rate_limit_max=100,
                    auth_rate_limit_window_seconds=60,
                )
                try:
                    with (
                        patch("app.main.configure_database", return_value=eng),
                        patch("app.core.security.settings", fake_sec),
                        patch("app.api.auth.settings", fake_sec),
                    ):
                        async with app.router.lifespan_context(app):
                            # Public health check still works without auth
                            self.assertEqual((await _call("GET", "/api/v1/health"))[0], 200)
                            # Protected endpoint rejects anonymous call
                            self.assertEqual((await _call("GET", "/api/v1/network/summary"))[0], 401)

                            # Register analyst user
                            st_r, _, br = await _call(
                                "POST",
                                "/api/v1/auth/register",
                                payload={"email": "analyst@example.com", "password": "Password123"},
                            )
                            self.assertEqual(st_r, 201)
                            tok = json.loads(br)["data"]["access_token"]

                            # Core & 6 original modules
                            for path, qs in [
                                ("/api/v1/health", ""),
                                ("/api/v1/network/summary", ""),
                                ("/api/v1/network/graph", ""),
                                ("/api/v1/network/criticality", ""),
                                ("/api/v1/network/single-points-of-failure", ""),
                                ("/api/v1/network/suppliers/SUP-095/dependencies", ""),
                                ("/api/v1/network/suppliers/SUP-095/impact", ""),
                                ("/api/v1/ml/model/metadata", ""),
                                ("/api/v1/ml/predictions/SUP-095", "feature_period=2026-Q4"),
                                ("/api/v1/ml/explanations/SUP-095", "feature_period=2026-Q4&top_k=5"),
                                ("/api/v1/recommendations/suppliers/SUP-095", "component_id=CMP-049&top_k=5"),
                                ("/api/v1/geographic/summary", ""),
                                ("/api/v1/geographic/regions", ""),
                                ("/api/v1/geographic/locations", "tier=1&risk_level=HIGH"),
                                ("/api/v1/geographic/locations/LOC-020", ""),
                                ("/api/v1/assistant/status", ""),
                            ]:
                                code, _, _ = await _call("GET", path, qs, token=tok)
                                self.assertEqual(code, 200, f"GET {path}?{qs} failed with {code}")

                            # Simulation + comparison round-trip
                            st1, _, b1 = await _call("POST", "/api/v1/simulation/run", payload={"supplier_id": "SUP-095", "severity": 100}, token=tok)
                            st2, _, b2 = await _call("POST", "/api/v1/simulation/run", payload={"supplier_id": "SUP-095", "severity": 40}, token=tok)
                            self.assertEqual(st1, 200)
                            self.assertEqual(st2, 200)
                            id1 = json.loads(b1)["persisted_id"]
                            id2 = json.loads(b2)["persisted_id"]

                            st_c, _, bc = await _call("POST", "/api/v1/simulations/comparisons", payload={"name": "Int", "simulation_ids": [id1, id2]}, token=tok)
                            self.assertEqual(st_c, 201)
                            cid = json.loads(bc)["data"]["id"]
                            self.assertEqual((await _call("DELETE", f"/api/v1/simulations/comparisons/{cid}", token=tok))[0], 200)
                            self.assertEqual((await _call("DELETE", f"/api/v1/simulations/history/{id1}", token=tok))[0], 200)

                            # PDF report + metadata history
                            st_p, hp, bp = await _call("POST", "/api/v1/reports/supplier-pdf", payload={"supplier_id": "SUP-095", "include_simulation": False}, token=tok)
                            self.assertEqual(st_p, 200)
                            self.assertTrue(bp.startswith(b"%PDF"))
                            rid = hp["x-report-id"]
                            self.assertEqual((await _call("DELETE", f"/api/v1/reports/history/{rid}", token=tok))[0], 200)

                            # Assistant missing key -> honest 503
                            fake_cfg = SimpleNamespace(gemini_api_key=None, gemini_model="gemini-2.5-flash", gemini_timeout_seconds=30.0)
                            with patch("app.services.assistant_service.settings", fake_cfg):
                                st_a, _, _ = await _call("POST", "/api/v1/assistant/chat", payload={"message": "summary"}, token=tok)
                                self.assertEqual(st_a, 503)

                            # Assistant conversation persistence round-trip
                            st_cv, _, bcv = await _call("POST", "/api/v1/assistant/conversations", payload={"title": "Test", "messages": [{"role": "user", "content": "hi"}]}, token=tok)
                            self.assertEqual(st_cv, 201)
                            cvid = json.loads(bcv)["data"]["id"]
                            self.assertEqual((await _call("DELETE", f"/api/v1/assistant/conversations/{cvid}", token=tok))[0], 200)
                finally:
                    eng.dispose()

        anyio.run(run)


if __name__ == "__main__":
    unittest.main()
