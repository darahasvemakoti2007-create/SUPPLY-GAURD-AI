"""Comprehensive P5 authentication, RBAC, CSRF, rate-limit, and data-isolation tests.

Always uses an isolated temporary SQLite database — never touches dev DB or secrets.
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

from app.core.config import CSRF_COOKIE_NAME, REFRESH_COOKIE_NAME  # noqa: E402
from app.core.security import auth_rate_limiter, hash_password  # noqa: E402
from app.db.database import configure_database, create_session_factory  # noqa: E402
from app.db.models import ReportRecord, SimulationRun, User  # noqa: E402
from app.main import app  # noqa: E402

TEST_JWT_SECRET = "test-only-jwt-secret-key-at-least-32-chars-long"


def _parse_cookies(headers: dict[str, list[str]]) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for raw in headers.get("set-cookie", []):
        pair = raw.split(";", 1)[0]
        if "=" in pair:
            k, v = pair.split("=", 1)
            cookies[k.strip()] = v.strip()
    return cookies


async def _call(
    method: str,
    path: str,
    payload: dict | None = None,
    token: str | None = None,
    cookies: dict[str, str] | None = None,
    extra_headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, list[str]], bytes]:
    status_code = 500
    headers: dict[str, list[str]] = {}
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
            for k, v in msg.get("headers", []):
                key = k.decode("latin-1").lower()
                headers.setdefault(key, []).append(v.decode("latin-1"))
        elif msg["type"] == "http.response.body":
            chunks.append(msg.get("body", b""))

    req_headers = [(b"host", b"testserver")]
    if token:
        req_headers.append((b"authorization", f"Bearer {token}".encode("ascii")))
    if cookies:
        cookie_str = "; ".join(f"{k}={v}" for k, v in cookies.items())
        req_headers.append((b"cookie", cookie_str.encode("latin-1")))
    if extra_headers:
        for k, v in extra_headers.items():
            req_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))
    if payload is not None:
        req_headers += [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(raw)).encode("ascii")),
        ]

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": req_headers,
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
    }
    await app(scope, receive, send)
    return status_code, headers, b"".join(chunks)


class TestAuthAndIsolation(unittest.TestCase):
    def _make_settings(self, rate_max: int = 50):
        return SimpleNamespace(
            jwt_secret_key=TEST_JWT_SECRET,
            jwt_access_expire_minutes=15,
            jwt_refresh_expire_days=7,
            cookie_secure=False,
            auth_rate_limit_max=rate_max,
            auth_rate_limit_window_seconds=60,
        )

    def test_auth_lifecycle_rbac_csrf_and_isolation(self) -> None:
        async def run() -> None:
            auth_rate_limiter.reset()
            with tempfile.TemporaryDirectory(prefix="supplyguard_p5_auth_") as tmp:
                url = f"sqlite:///{(Path(tmp) / 'auth.db').as_posix()}"
                cfg = Config(str(BACKEND_DIR / "alembic.ini"))
                cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
                cfg.cmd_opts = type("O", (), {"x": [f"db_url={url}"]})()
                command.upgrade(cfg, "head")
                eng = configure_database(url)
                Session = create_session_factory(eng)
                fake_sec = self._make_settings()
                try:
                    # Seed an ADMIN, a VIEWER, and legacy NULL-owner records
                    with Session() as db:
                        admin = User(
                            email="admin@example.com",
                            password_hash=hash_password("AdminPass123"),
                            role="ADMIN",
                            is_active=True,
                        )
                        viewer = User(
                            email="viewer@example.com",
                            password_hash=hash_password("ViewerPass123"),
                            role="VIEWER",
                            is_active=True,
                        )
                        legacy_sim = SimulationRun(
                            owner_user_id=None,
                            supplier_id="SUP-095",
                            scenario_type="supplier_shutdown",
                            severity=100.0,
                            feature_period="2026-Q4",
                            result_json={"total_affected_entities": 5},
                            is_simulated=True,
                            data_origin="synthetic",
                        )
                        legacy_rep = ReportRecord(
                            owner_user_id=None,
                            supplier_id="SUP-095",
                            feature_period="2026-Q4",
                            include_simulation=False,
                            scenario_type=None,
                            severity=None,
                            filename="legacy.pdf",
                            data_origin="synthetic",
                        )
                        db.add_all([admin, viewer, legacy_sim, legacy_rep])
                        db.commit()
                        db.refresh(admin)
                        db.refresh(legacy_sim)
                        db.refresh(legacy_rep)
                        admin_id = admin.id
                        legacy_sim_id = legacy_sim.id
                        legacy_rep_id = legacy_rep.id
                        # Argon2id hash must never store plaintext password
                        self.assertTrue(admin.password_hash.startswith("$argon2id$"))
                        self.assertNotIn("AdminPass123", admin.password_hash)

                    with (
                        patch("app.main.configure_database", return_value=eng),
                        patch("app.core.security.settings", fake_sec),
                        patch("app.api.auth.settings", fake_sec),
                    ):
                        async with app.router.lifespan_context(app):
                            # 1. Security headers present on responses
                            st_h, h_h, _ = await _call("GET", "/api/v1/health")
                            self.assertEqual(st_h, 200)
                            self.assertEqual(h_h.get("x-content-type-options"), ["nosniff"])
                            self.assertEqual(h_h.get("x-frame-options"), ["DENY"])

                            # 2. Unauthenticated requests blocked on protected routes
                            for p in [
                                "/api/v1/network/summary",
                                "/api/v1/simulations/history",
                                "/api/v1/reports/history",
                                "/api/v1/assistant/conversations",
                                "/api/v1/admin/users",
                            ]:
                                code, _, _ = await _call("GET", p)
                                self.assertEqual(code, 401, f"Expected 401 for {p}")

                            # 3. Register Alice (attempts to inject role=ADMIN -> ignored, gets ANALYST)
                            st_a, h_a, b_a = await _call(
                                "POST",
                                "/api/v1/auth/register",
                                payload={"email": "alice@example.com", "password": "Password123", "role": "ADMIN"},
                            )
                            self.assertEqual(st_a, 201)
                            data_a = json.loads(b_a)["data"]
                            self.assertEqual(data_a["user"]["role"], "ANALYST")
                            self.assertNotIn("password_hash", b_a.decode())
                            alice_tok = data_a["access_token"]
                            alice_cookies = _parse_cookies(h_a)
                            self.assertIn(REFRESH_COOKIE_NAME, alice_cookies)
                            self.assertIn(CSRF_COOKIE_NAME, alice_cookies)

                            # Duplicate registration -> 409
                            st_dup, _, _ = await _call(
                                "POST",
                                "/api/v1/auth/register",
                                payload={"email": "alice@example.com", "password": "Password123"},
                            )
                            self.assertEqual(st_dup, 409)

                            # Weak password -> 400/422
                            st_weak, _, _ = await _call(
                                "POST",
                                "/api/v1/auth/register",
                                payload={"email": "weak@example.com", "password": "short"},
                            )
                            self.assertIn(st_weak, (400, 422))

                            # Register Bob
                            _, _, b_b = await _call(
                                "POST",
                                "/api/v1/auth/register",
                                payload={"email": "bob@example.com", "password": "Password123"},
                            )
                            bob_tok = json.loads(b_b)["data"]["access_token"]

                            # 4. Alice runs simulations & generates report & saves conversation
                            st_s1, _, b_s1 = await _call(
                                "POST",
                                "/api/v1/simulation/run",
                                payload={"supplier_id": "SUP-095", "severity": 100},
                                token=alice_tok,
                            )
                            self.assertEqual(st_s1, 200)
                            sim_id = json.loads(b_s1)["persisted_id"]

                            _, h_p, _ = await _call(
                                "POST",
                                "/api/v1/reports/supplier-pdf",
                                payload={"supplier_id": "SUP-095", "include_simulation": False},
                                token=alice_tok,
                            )
                            rep_id = h_p["x-report-id"][0]

                            _, _, b_cv = await _call(
                                "POST",
                                "/api/v1/assistant/conversations",
                                payload={"title": "Alice private", "messages": [{"role": "user", "content": "secret"}]},
                                token=alice_tok,
                            )
                            conv_id = json.loads(b_cv)["data"]["id"]

                            # 5. Cross-user isolation: Bob CANNOT see/delete Alice's OR legacy records
                            self.assertEqual((await _call("GET", f"/api/v1/simulations/history/{sim_id}", token=bob_tok))[0], 404)
                            self.assertEqual((await _call("DELETE", f"/api/v1/simulations/history/{sim_id}", token=bob_tok))[0], 404)
                            self.assertEqual((await _call("GET", f"/api/v1/simulations/history/{legacy_sim_id}", token=bob_tok))[0], 404)
                            self.assertEqual((await _call("GET", f"/api/v1/reports/history/{rep_id}", token=bob_tok))[0], 404)
                            self.assertEqual((await _call("DELETE", f"/api/v1/reports/history/{rep_id}", token=bob_tok))[0], 404)
                            self.assertEqual((await _call("GET", f"/api/v1/reports/history/{legacy_rep_id}", token=bob_tok))[0], 404)
                            self.assertEqual((await _call("GET", f"/api/v1/assistant/conversations/{conv_id}", token=bob_tok))[0], 404)
                            self.assertEqual((await _call("DELETE", f"/api/v1/assistant/conversations/{conv_id}", token=bob_tok))[0], 404)

                            # Bob cannot create a comparison referencing Alice's simulation
                            _, _, b_bs = await _call(
                                "POST",
                                "/api/v1/simulation/run",
                                payload={"supplier_id": "SUP-095", "severity": 30},
                                token=bob_tok,
                            )
                            bob_sim_id = json.loads(b_bs)["persisted_id"]
                            st_xcomp, _, _ = await _call(
                                "POST",
                                "/api/v1/simulations/comparisons",
                                payload={"name": "Cross", "simulation_ids": [bob_sim_id, sim_id]},
                                token=bob_tok,
                            )
                            self.assertEqual(st_xcomp, 404)

                            # Legacy records are hidden from Alice's history listing too
                            _, _, b_hist = await _call("GET", "/api/v1/simulations/history", token=alice_tok)
                            self.assertEqual(json.loads(b_hist)["data"]["total"], 1)

                            # 6. CSRF enforcement & refresh rotation + reuse revocation
                            st_nocsrf, _, _ = await _call("POST", "/api/v1/auth/refresh", cookies=alice_cookies)
                            self.assertEqual(st_nocsrf, 403)

                            st_ref, h_ref, b_ref = await _call(
                                "POST",
                                "/api/v1/auth/refresh",
                                cookies=alice_cookies,
                                extra_headers={"X-CSRF-Token": alice_cookies[CSRF_COOKIE_NAME]},
                            )
                            self.assertEqual(st_ref, 200)
                            rotated_cookies = _parse_cookies(h_ref)
                            new_alice_tok = json.loads(b_ref)["data"]["access_token"]
                            self.assertTrue(bool(new_alice_tok))

                            # Reuse old revoked refresh token -> 401 AND revokes rotated token too!
                            st_reuse, _, _ = await _call(
                                "POST",
                                "/api/v1/auth/refresh",
                                cookies=alice_cookies,
                                extra_headers={"X-CSRF-Token": alice_cookies[CSRF_COOKIE_NAME]},
                            )
                            self.assertEqual(st_reuse, 401)
                            st_after, _, _ = await _call(
                                "POST",
                                "/api/v1/auth/refresh",
                                cookies=rotated_cookies,
                                extra_headers={"X-CSRF-Token": rotated_cookies[CSRF_COOKIE_NAME]},
                            )
                            self.assertEqual(st_after, 401)

                            # 7. RBAC: VIEWER can read analytics, CANNOT write/simulate/admin
                            _, _, b_v = await _call(
                                "POST",
                                "/api/v1/auth/login",
                                payload={"email": "viewer@example.com", "password": "ViewerPass123"},
                            )
                            viewer_tok = json.loads(b_v)["data"]["access_token"]
                            self.assertEqual((await _call("GET", "/api/v1/network/summary", token=viewer_tok))[0], 200)
                            self.assertEqual((await _call("POST", "/api/v1/simulation/run", payload={"supplier_id": "SUP-095", "severity": 50}, token=viewer_tok))[0], 403)
                            self.assertEqual((await _call("POST", "/api/v1/reports/supplier-pdf", payload={"supplier_id": "SUP-095"}, token=viewer_tok))[0], 403)
                            self.assertEqual((await _call("GET", "/api/v1/admin/users", token=viewer_tok))[0], 403)
                            self.assertEqual((await _call("GET", "/api/v1/admin/users", token=alice_tok))[0], 403)

                            # 8. ADMIN can list users, cannot self-demote or deactivate self
                            _, _, b_ad = await _call(
                                "POST",
                                "/api/v1/auth/login",
                                payload={"email": "admin@example.com", "password": "AdminPass123"},
                            )
                            admin_tok = json.loads(b_ad)["data"]["access_token"]
                            st_u, _, b_u = await _call("GET", "/api/v1/admin/users", token=admin_tok)
                            self.assertEqual(st_u, 200)
                            self.assertGreaterEqual(json.loads(b_u)["data"]["total"], 4)
                            st_self, _, _ = await _call(
                                "PATCH",
                                f"/api/v1/admin/users/{admin_id}",
                                payload={"role": "VIEWER"},
                                token=admin_tok,
                            )
                            self.assertEqual(st_self, 400)

                            # 9. Invalid password -> 401
                            st_bad, _, _ = await _call(
                                "POST",
                                "/api/v1/auth/login",
                                payload={"email": "admin@example.com", "password": "WrongPassword1"},
                            )
                            self.assertEqual(st_bad, 401)
                finally:
                    eng.dispose()

        anyio.run(run)

    def test_auth_rate_limiting_triggers_429(self) -> None:
        async def run() -> None:
            auth_rate_limiter.reset()
            with tempfile.TemporaryDirectory(prefix="supplyguard_p5_rl_") as tmp:
                url = f"sqlite:///{(Path(tmp) / 'rl.db').as_posix()}"
                cfg = Config(str(BACKEND_DIR / "alembic.ini"))
                cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
                cfg.cmd_opts = type("O", (), {"x": [f"db_url={url}"]})()
                command.upgrade(cfg, "head")
                eng = configure_database(url)
                fake_sec = self._make_settings(rate_max=3)
                try:
                    with (
                        patch("app.main.configure_database", return_value=eng),
                        patch("app.core.security.settings", fake_sec),
                        patch("app.api.auth.settings", fake_sec),
                    ):
                        async with app.router.lifespan_context(app):
                            for _ in range(3):
                                st, _, _ = await _call("POST", "/api/v1/auth/login", payload={"email": "x@example.com", "password": "bad"})
                                self.assertEqual(st, 401)
                            st_rl, h_rl, _ = await _call("POST", "/api/v1/auth/login", payload={"email": "x@example.com", "password": "bad"})
                            self.assertEqual(st_rl, 429)
                            self.assertIn("retry-after", h_rl)
                finally:
                    eng.dispose()

        anyio.run(run)


if __name__ == "__main__":
    unittest.main()
