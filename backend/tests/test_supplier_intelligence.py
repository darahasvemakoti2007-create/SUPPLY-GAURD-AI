"""Tests for P8 Supplier Intelligence 360 endpoints and service integration."""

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
from app.db.database import configure_database, create_session_factory  # noqa: E402
from app.db.models import SimulationRun  # noqa: E402
from app.main import app  # noqa: E402
from app.services.graph_service import load_supply_chain_graph  # noqa: E402

TEST_JWT_SECRET = "test-only-jwt-secret-key-at-least-32-chars-long"


async def _call(
    method: str,
    path: str,
    payload: dict | None = None,
    token: str | None = None,
) -> tuple[int, dict]:
    status_code = 500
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
        elif msg["type"] == "http.response.body":
            chunks.append(msg.get("body", b""))

    req_headers = [(b"host", b"testserver")]
    if token:
        req_headers.append((b"authorization", f"Bearer {token}".encode("ascii")))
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
        "path": path.split("?", 1)[0],
        "raw_path": path.split("?", 1)[0].encode("ascii"),
        "query_string": (path.split("?", 1)[1] if "?" in path else "").encode("ascii"),
        "headers": req_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    await app(scope, receive, send)
    body = b"".join(chunks).decode("utf-8")
    return status_code, json.loads(body) if body else {}


def _req(method: str, path: str, payload: dict | None = None, token: str | None = None):
    return anyio.run(_call, method, path, payload, token)


class TestSupplierIntelligence360(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls._tmpdir.name) / "test_p8.db"
        cls.db_url = f"sqlite:///{cls.db_path}"
        alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        alembic_cfg.cmd_opts = type("O", (), {"x": [f"db_url={cls.db_url}"]})()
        command.upgrade(alembic_cfg, "head")
        eng = configure_database(cls.db_url)
        cls.session_factory = create_session_factory(eng)
        cls.graph = load_supply_chain_graph()
        app.state.graph = cls.graph
        cls._secret_patch = patch(
            "app.core.security.settings",
            SimpleNamespace(
                jwt_secret_key=TEST_JWT_SECRET,
                jwt_access_expire_minutes=30,
                jwt_refresh_expire_days=7,
                cookie_secure=False,
                auth_rate_limit_max=100,
                auth_rate_limit_window_seconds=60,
            ),
        )
        cls._secret_patch.start()
        auth_rate_limiter.reset()

        status_a, body_a = _req(
            "POST", "/api/v1/auth/register", {"email": "p8a@example.com", "password": "Password1"}
        )
        assert status_a == 201, body_a
        cls.token_a = body_a["data"]["access_token"]
        cls.user_a_id = body_a["data"]["user"]["id"]

        status_b, body_b = _req(
            "POST", "/api/v1/auth/register", {"email": "p8b@example.com", "password": "Password1"}
        )
        assert status_b == 201, body_b
        cls.token_b = body_b["data"]["access_token"]

        # Seed a simulation run owned by user A for SUP-095
        with cls.session_factory() as db:
            db.add(
                SimulationRun(
                    owner_user_id=cls.user_a_id,
                    supplier_id="SUP-095",
                    scenario_type="supplier_shutdown",
                    severity=100.0,
                    feature_period="2026-Q4",
                    result_json={
                        "total_affected_entities": 5,
                        "data_origin": "synthetic",
                        "criticality_impact_summary": {
                            "overall_severity_band": "HIGH",
                            "peak_downstream_impact_pct": 85.0,
                            "direct_annual_spend_at_risk_usd_k": 1200.0,
                        },
                    },
                    is_simulated=True,
                    data_origin="synthetic",
                )
            )
            db.commit()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._secret_patch.stop()
        cls._tmpdir.cleanup()

    def test_requires_authentication(self) -> None:
        status, _ = _req("GET", "/api/v1/suppliers")
        self.assertEqual(status, 401)
        status, _ = _req("GET", "/api/v1/suppliers/SUP-095/profile")
        self.assertEqual(status, 401)

    def test_directory_pagination_and_filters(self) -> None:
        status, filters_body = _req("GET", "/api/v1/suppliers/filters", token=self.token_a)
        self.assertEqual(status, 200)
        self.assertTrue(filters_body["is_synthetic"])
        self.assertGreater(filters_body["data"]["total_suppliers"], 0)
        self.assertIn(1, filters_body["data"]["tiers"])

        status, body = _req(
            "GET",
            "/api/v1/suppliers?limit=5&offset=0&tier=1&sort_by=criticality_score_100&sort_order=desc",
            token=self.token_a,
        )
        self.assertEqual(status, 200)
        items = body["data"]["items"]
        self.assertLessEqual(len(items), 5)
        self.assertTrue(all(i["tier"] == 1 for i in items))
        scores = [i["criticality_score_100"] for i in items]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_directory_search_and_invalid_sort(self) -> None:
        status, body = _req("GET", "/api/v1/suppliers?search=SUP-095", token=self.token_a)
        self.assertEqual(status, 200)
        ids = [i["supplier_id"] for i in body["data"]["items"]]
        self.assertIn("SUP-095", ids)

        status, _ = _req("GET", "/api/v1/suppliers?sort_by=invalid_col", token=self.token_a)
        self.assertEqual(status, 400)

    def test_profile_and_cross_user_isolation(self) -> None:
        status_a, body_a = _req("GET", "/api/v1/suppliers/SUP-095/profile", token=self.token_a)
        self.assertEqual(status_a, 200)
        data_a = body_a["data"]
        self.assertEqual(data_a["supplier"]["supplier_id"], "SUP-095")
        self.assertTrue(data_a["is_synthetic"])
        self.assertGreater(len(data_a["history"]), 0)
        self.assertEqual(data_a["simulation_history_total"], 1)

        # User B must NOT see User A's simulation history on the same supplier profile
        status_b, body_b = _req("GET", "/api/v1/suppliers/SUP-095/profile", token=self.token_b)
        self.assertEqual(status_b, 200)
        self.assertEqual(body_b["data"]["simulation_history_total"], 0)
        self.assertEqual(body_b["data"]["simulation_history"], [])

    def test_profile_not_found(self) -> None:
        status, _ = _req("GET", "/api/v1/suppliers/SUP-DOES-NOT-EXIST/profile", token=self.token_a)
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
