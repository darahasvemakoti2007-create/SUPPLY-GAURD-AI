"""Unit and API tests for the grounded Gemini AI Supply Chain Assistant.

Uses mocked Gemini clients exclusively — zero real paid API calls.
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
from app.services.assistant_service import (  # noqa: E402
    MAX_HISTORY_MESSAGES,
    MAX_MESSAGE_LENGTH,
    AssistantConfigError,
    AssistantUpstreamError,
    chat_with_assistant,
    get_assistant_status,
)
from app.services.graph_service import DEFAULT_DATA_DIR, load_supply_chain_graph  # noqa: E402


class _MockGeminiClient:
    def __init__(self, text: str = "Grounded synthetic summary.", exc: Exception | None = None) -> None:
        self.last_prompt: str | None = None
        self.last_model: str | None = None
        self._text = text
        self._exc = exc
        self.models = self

    def generate_content(self, model: str, contents: str, config=None):
        self.last_model = model
        self.last_prompt = contents
        if self._exc is not None:
            raise self._exc
        return SimpleNamespace(text=self._text)


async def _asgi_post(path: str, payload: dict, token: str | None = None) -> tuple[int, dict]:
    status_code = 500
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
    return status_code, json.loads(b"".join(body_chunks).decode("utf-8"))


class TestAssistantService(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.graph = load_supply_chain_graph(DEFAULT_DATA_DIR)
        cls._tmp = tempfile.TemporaryDirectory(prefix="supplyguard_asst_test_")
        url = f"sqlite:///{(Path(cls._tmp.name) / 'asst.db').as_posix()}"
        cfg = Config(str(BACKEND_DIR / "alembic.ini"))
        cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
        cfg.cmd_opts = type("O", (), {"x": [f"db_url={url}"]})()
        command.upgrade(cfg, "head")
        cls.engine = configure_database(url)
        cls.fake_sec = SimpleNamespace(
            jwt_secret_key=TEST_JWT_SECRET,
            jwt_access_expire_minutes=15,
            jwt_refresh_expire_days=7,
            cookie_secure=False,
            auth_rate_limit_max=100,
            auth_rate_limit_window_seconds=60,
        )
        auth_rate_limiter.reset()
        with (
            patch("app.main.configure_database", return_value=cls.engine),
            patch("app.core.security.settings", cls.fake_sec),
            patch("app.api.auth.settings", cls.fake_sec),
        ):
            _, body = anyio.run(
                _asgi_post,
                "/api/v1/auth/register",
                {"email": "asst@example.com", "password": "Password123"},
            )
            cls.token = body["data"]["access_token"]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.engine.dispose()
        cls._tmp.cleanup()

    def test_status_never_exposes_api_key(self) -> None:
        fake_settings = SimpleNamespace(
            gemini_api_key="SUPER_SECRET_TEST_KEY_12345",
            gemini_model="gemini-2.5-flash",
            gemini_timeout_seconds=30.0,
        )
        with patch("app.services.assistant_service.settings", fake_settings):
            status = get_assistant_status()
        self.assertTrue(status["configured"])
        self.assertNotIn("SUPER_SECRET_TEST_KEY_12345", json.dumps(status))

    def test_missing_api_key_raises_config_error_and_503(self) -> None:
        fake_settings = SimpleNamespace(
            gemini_api_key=None,
            gemini_model="gemini-2.5-flash",
            gemini_timeout_seconds=30.0,
            data_dir=DEFAULT_DATA_DIR,
            model_dir=BACKEND_DIR / "ml",
        )
        with (
            patch("app.services.assistant_service.settings", fake_settings),
            patch("app.main.configure_database", return_value=self.engine),
            patch("app.core.security.settings", self.fake_sec),
            patch("app.api.auth.settings", self.fake_sec),
        ):
            with self.assertRaises(AssistantConfigError):
                chat_with_assistant("Give me a network summary", graph=self.graph)
            code, body = anyio.run(_asgi_post, "/api/v1/assistant/chat", {"message": "Give me a network summary"}, self.token)
            self.assertEqual(code, 503)
            self.assertIn("GEMINI_API_KEY", body["detail"])

    def test_input_validation_empty_oversized_and_bad_history(self) -> None:
        mock = _MockGeminiClient()
        with self.assertRaises(ValueError):
            chat_with_assistant("   ", graph=self.graph, gemini_client=mock)
        with self.assertRaises(ValueError):
            chat_with_assistant("a" * (MAX_MESSAGE_LENGTH + 1), graph=self.graph, gemini_client=mock)
        with self.assertRaises(ValueError):
            chat_with_assistant(
                "hello",
                conversation_history=[{"role": "system", "content": "hack"}],
                graph=self.graph,
                gemini_client=mock,
            )
        with self.assertRaises(ValueError):
            chat_with_assistant(
                "hello",
                conversation_history=[{"role": "user", "content": "hi"}] * (MAX_HISTORY_MESSAGES + 1),
                graph=self.graph,
                gemini_client=mock,
            )

        with (
            patch("app.main.configure_database", return_value=self.engine),
            patch("app.core.security.settings", self.fake_sec),
            patch("app.api.auth.settings", self.fake_sec),
        ):
            code_empty, _ = anyio.run(_asgi_post, "/api/v1/assistant/chat", {"message": ""}, self.token)
            self.assertEqual(code_empty, 422)
            code_big, _ = anyio.run(_asgi_post, "/api/v1/assistant/chat", {"message": "x" * (MAX_MESSAGE_LENGTH + 5)}, self.token)
            self.assertEqual(code_big, 422)

    def test_supplier_context_validation_and_unknown_supplier_note(self) -> None:
        mock = _MockGeminiClient("No records found for SUP-999.")
        with self.assertRaises(KeyError):
            chat_with_assistant("Explain risk", supplier_id="SUP-999", graph=self.graph, gemini_client=mock)

        # Unknown supplier mentioned in free text adds unavailable note instead of crashing
        res = chat_with_assistant("What is the risk of SUP-999?", graph=self.graph, gemini_client=mock)
        self.assertIn("SUP-999", mock.last_prompt or "")
        self.assertIn("does not exist", mock.last_prompt or "")
        self.assertTrue(res["is_synthetic"])

    def test_grounded_sup095_response_includes_real_facts_and_in_review(self) -> None:
        mock = _MockGeminiClient("SUP-095 (synthetic) has IN_REVIEW backup candidates and is NOT approved.")
        res = chat_with_assistant(
            "Explain SUP-095 risk, simulate 100% shutdown, and list alternative suppliers.",
            supplier_id="SUP-095",
            graph=self.graph,
            gemini_client=mock,
        )
        self.assertTrue(res["is_synthetic"])
        self.assertTrue(res["is_simulated_context"])
        self.assertIn("not shap", res["disclaimer"].lower())
        self.assertIn("not approved", res["disclaimer"].lower())
        self.assertIn("simulation_service.run_cascading_simulation", res["data_sources_used"])
        self.assertIn("recommendation_service.recommend_alternative_suppliers", res["data_sources_used"])
        self.assertIn("IN_REVIEW", mock.last_prompt or "")
        self.assertIn("SUP-095", mock.last_prompt or "")
        self.assertNotIn("GEMINI_API_KEY=", json.dumps(res))

    def test_gemini_timeout_quota_and_malformed_errors(self) -> None:
        with self.assertRaises(AssistantUpstreamError) as ctx_t:
            chat_with_assistant("network summary", graph=self.graph, gemini_client=_MockGeminiClient(exc=TimeoutError("timed out")))
        self.assertEqual(ctx_t.exception.status_code, 504)

        with self.assertRaises(AssistantUpstreamError) as ctx_q:
            chat_with_assistant("network summary", graph=self.graph, gemini_client=_MockGeminiClient(exc=RuntimeError("429 RESOURCE_EXHAUSTED quota")))
        self.assertEqual(ctx_q.exception.status_code, 429)

        with self.assertRaises(AssistantUpstreamError) as ctx_e:
            chat_with_assistant("network summary", graph=self.graph, gemini_client=_MockGeminiClient(text="   "))
        self.assertEqual(ctx_e.exception.status_code, 502)


if __name__ == "__main__":
    unittest.main()
