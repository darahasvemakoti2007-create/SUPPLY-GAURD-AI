"""Tests for PDF executive risk report generation service and API."""

from __future__ import annotations

import base64
import json
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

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
from app.services.graph_service import DEFAULT_DATA_DIR, load_supply_chain_graph  # noqa: E402
from app.services.report_service import generate_supplier_pdf_report  # noqa: E402

TEST_JWT_SECRET = "test-only-jwt-secret-key-at-least-32-chars-long"


def _extract_pdf_text_approx(pdf_bytes: bytes) -> str:
    """Decode ReportLab ASCII85Decode + FlateDecode streams without extra deps."""
    chunks = [pdf_bytes.decode("latin-1", errors="ignore")]
    start = 0
    while True:
        s_idx = pdf_bytes.find(b"stream", start)
        if s_idx == -1:
            break
        s_idx += len(b"stream")
        if pdf_bytes[s_idx:s_idx + 2] == b"\r\n":
            s_idx += 2
        elif pdf_bytes[s_idx:s_idx + 1] == b"\n":
            s_idx += 1
        e_idx = pdf_bytes.find(b"endstream", s_idx)
        if e_idx == -1:
            break
        raw = pdf_bytes[s_idx:e_idx].strip(b"\r\n")
        decoded_flate = None
        try:
            decoded_flate = zlib.decompress(raw)
        except zlib.error:
            try:
                decoded_flate = zlib.decompress(base64.a85decode(raw, adobe=True))
            except Exception:
                pass
        if decoded_flate is not None:
            chunks.append(decoded_flate.decode("latin-1", errors="ignore"))
        start = e_idx + len(b"endstream")
    return "\n".join(chunks)


async def _asgi_post(path: str, payload: dict, token: str | None = None) -> tuple[int, dict[str, str], bytes]:
    status_code = 500
    headers: dict[str, str] = {}
    body_chunks: list[bytes] = []
    raw_body = json.dumps(payload).encode("utf-8")
    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(msg):
        nonlocal status_code
        if msg["type"] == "http.response.start":
            status_code = msg["status"]
            headers.update({k.decode("latin-1").lower(): v.decode("latin-1") for k, v in msg.get("headers", [])})
        elif msg["type"] == "http.response.body":
            body_chunks.append(msg.get("body", b""))

    req_headers = [
        (b"host", b"testserver"),
        (b"content-type", b"application/json"),
        (b"content-length", str(len(raw_body)).encode("ascii")),
    ]
    if token:
        req_headers.append((b"authorization", f"Bearer {token}".encode("ascii")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": req_headers,
        "client": ("127.0.0.1", 50000),
        "server": ("testserver", 80),
    }
    async with app.router.lifespan_context(app):
        await app(scope, receive, send)
    return status_code, headers, b"".join(body_chunks)


class TestReportService(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.graph = load_supply_chain_graph(DEFAULT_DATA_DIR)

    def test_valid_pdf_with_simulation_and_disclaimers(self) -> None:
        pdf_bytes, filename = generate_supplier_pdf_report(
            supplier_id="SUP-095",
            feature_period="2026-Q4",
            include_simulation=True,
            scenario_type="supplier_shutdown",
            severity=100.0,
            graph=self.graph,
        )
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))
        self.assertTrue(filename.endswith(".pdf"))
        self.assertIn("SUP-095", filename)
        self.assertGreater(len(pdf_bytes), 2000)

        text = _extract_pdf_text_approx(pdf_bytes)
        self.assertIn("SYNTHETIC DEMO DATA", text)
        self.assertIn("NOT SHAP", text)
        self.assertIn("HYPOTHETICAL", text)
        self.assertIn("NOT approved", text)
        # Ensure no server paths or secret names leak into PDF content
        self.assertNotIn("/mnt/c/", text)
        self.assertNotIn("C:\\Users", text)
        self.assertNotIn("API_KEY", text)

    def test_pdf_without_simulation(self) -> None:
        pdf_bytes, filename = generate_supplier_pdf_report(
            supplier_id="SUP-001",
            feature_period="2026-Q4",
            include_simulation=False,
            graph=self.graph,
        )
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))
        self.assertNotIn("with-sim", filename)

    def test_invalid_supplier_and_severity(self) -> None:
        with self.assertRaises(KeyError):
            generate_supplier_pdf_report("SUP-999", graph=self.graph)
        with self.assertRaises(ValueError):
            generate_supplier_pdf_report("SUP-095", include_simulation=True, severity=150.0, graph=self.graph)

    def test_api_endpoint_content_type_and_errors(self) -> None:
        from types import SimpleNamespace

        auth_rate_limiter.reset()
        with tempfile.TemporaryDirectory(prefix="supplyguard_report_api_") as tmp:
            db_url = f"sqlite:///{(Path(tmp) / 'reports_test.db').as_posix()}"
            cfg = Config(str(BACKEND_DIR / "alembic.ini"))
            cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
            cfg.cmd_opts = type("Opts", (), {"x": [f"db_url={db_url}"]})()
            command.upgrade(cfg, "head")
            engine = configure_database(db_url)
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
                    patch("app.main.configure_database", return_value=engine),
                    patch("app.core.security.settings", fake_sec),
                    patch("app.api.auth.settings", fake_sec),
                ):
                    st_r, _, body_r = anyio.run(
                        _asgi_post,
                        "/api/v1/auth/register",
                        {"email": "rep@example.com", "password": "Password123"},
                    )
                    self.assertEqual(st_r, 201)
                    tok = json.loads(body_r)["data"]["access_token"]

                    status, headers, body = anyio.run(
                        _asgi_post,
                        "/api/v1/reports/supplier-pdf",
                        {"supplier_id": "SUP-095", "feature_period": "2026-Q4", "include_simulation": True, "severity": 80},
                        tok,
                    )
                    self.assertEqual(status, 200)
                    self.assertEqual(headers.get("content-type"), "application/pdf")
                    self.assertIn("attachment; filename=", headers.get("content-disposition", ""))
                    self.assertEqual(headers.get("x-data-origin"), "synthetic")
                    self.assertTrue(headers.get("x-report-id"))
                    self.assertTrue(body.startswith(b"%PDF"))

                    status_404, _, _ = anyio.run(
                        _asgi_post,
                        "/api/v1/reports/supplier-pdf",
                        {"supplier_id": "SUP-999"},
                        tok,
                    )
                    self.assertEqual(status_404, 404)

                    status_422, _, _ = anyio.run(
                        _asgi_post,
                        "/api/v1/reports/supplier-pdf",
                        {"supplier_id": "SUP-095", "severity": 150},
                        tok,
                    )
                    self.assertEqual(status_422, 422)
            finally:
                engine.dispose()


if __name__ == "__main__":
    unittest.main()
