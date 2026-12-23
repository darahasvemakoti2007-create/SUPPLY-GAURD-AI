"""Isolated SQLite persistence & Alembic migration tests for P3.

Always uses a temporary SQLite database — NEVER touches backend/data/db/supplyguard.db.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.database import create_db_engine, create_session_factory  # noqa: E402
from app.db.models import AssistantMessage, ReportRecord, SimulationRun, User  # noqa: E402
from app.db.repositories import (  # noqa: E402
    create_assistant_conversation,
    create_simulation_comparison,
    delete_assistant_conversation,
    delete_report_record,
    delete_simulation_run,
    get_assistant_conversation,
    get_report_record,
    get_simulation_run,
    list_assistant_conversations,
    list_report_records,
    list_simulation_comparisons,
    list_simulation_runs,
    save_report_record,
    save_simulation_run,
)
from app.services.graph_service import DEFAULT_DATA_DIR, load_supply_chain_graph  # noqa: E402
from app.services.simulation_service import run_cascading_simulation  # noqa: E402


def _run_alembic_upgrade(db_url: str) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.cmd_opts = type("Opts", (), {"x": [f"db_url={db_url}"]})()
    command.upgrade(cfg, "head")


class TestPersistenceLayer(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="supplyguard_p3_test_")
        self.db_path = Path(self._tmp.name) / "test.db"
        self.db_url = f"sqlite:///{self.db_path.as_posix()}"
        _run_alembic_upgrade(self.db_url)
        self.engine = create_db_engine(self.db_url)
        self.Session = create_session_factory(self.engine)
        self.graph = load_supply_chain_graph(DEFAULT_DATA_DIR)
        with self.Session() as db:
            owner = User(email="owner@example.com", password_hash="hashed", role="ANALYST", is_active=True)
            db.add(owner)
            db.commit()
            db.refresh(owner)
            self.owner_id = owner.id

    def tearDown(self) -> None:
        self.engine.dispose()
        self._tmp.cleanup()

    def test_alembic_migration_creates_all_tables_and_integrity_passes(self) -> None:
        tables = set(inspect(self.engine).get_table_names())
        expected = {
            "alembic_version",
            "users",
            "refresh_tokens",
            "simulation_runs",
            "simulation_comparisons",
            "report_records",
            "assistant_conversations",
            "assistant_messages",
        }
        self.assertTrue(expected.issubset(tables))
        with self.engine.connect() as conn:
            res = conn.execute(text("PRAGMA integrity_check")).scalar_one()
            self.assertEqual(res, "ok")

    def test_simulation_persistence_pagination_and_delete(self) -> None:
        r1_out = run_cascading_simulation("SUP-095", severity=100.0, graph=self.graph)
        r2_out = run_cascading_simulation("SUP-095", severity=50.0, graph=self.graph)
        with self.Session() as db:
            row1 = save_simulation_run(db, "SUP-095", "supplier_shutdown", 100.0, "2026-Q4", r1_out, owner_user_id=self.owner_id)
            row2 = save_simulation_run(db, "SUP-095", "supplier_shutdown", 50.0, "2026-Q4", r2_out, owner_user_id=self.owner_id)
            page1 = list_simulation_runs(db, owner_user_id=self.owner_id, limit=1, offset=0)
            self.assertEqual(page1["total"], 2)
            self.assertEqual(len(page1["items"]), 1)
            self.assertIsNotNone(get_simulation_run(db, row1.id, owner_user_id=self.owner_id))
            self.assertTrue(delete_simulation_run(db, row1.id, owner_user_id=self.owner_id))
            self.assertIsNone(get_simulation_run(db, row1.id, owner_user_id=self.owner_id))
            self.assertFalse(delete_simulation_run(db, "nonexistent-id", owner_user_id=self.owner_id))
            with self.assertRaises(ValueError):
                list_simulation_runs(db, owner_user_id=self.owner_id, limit=999, offset=0)
            self.assertIsNotNone(get_simulation_run(db, row2.id, owner_user_id=self.owner_id))

    def test_comparison_validation_and_persistence(self) -> None:
        r1 = run_cascading_simulation("SUP-095", severity=100.0, graph=self.graph)
        r2 = run_cascading_simulation("SUP-095", severity=40.0, graph=self.graph)
        with self.Session() as db:
            s1 = save_simulation_run(db, "SUP-095", "supplier_shutdown", 100.0, "2026-Q4", r1, owner_user_id=self.owner_id)
            s2 = save_simulation_run(db, "SUP-095", "supplier_shutdown", 40.0, "2026-Q4", r2, owner_user_id=self.owner_id)
            with self.assertRaises(KeyError):
                create_simulation_comparison(db, [s1.id, "missing-id"], owner_user_id=self.owner_id, name="Bad")
            with self.assertRaises(ValueError):
                create_simulation_comparison(db, [s1.id, s1.id], owner_user_id=self.owner_id, name="Duplicate")
            comp = create_simulation_comparison(db, [s1.id, s2.id], owner_user_id=self.owner_id, name="Severity Check")
            self.assertEqual(comp.comparison_json["highest_peak_impact_simulation_id"], s1.id)
            listed = list_simulation_comparisons(db, owner_user_id=self.owner_id)
            self.assertEqual(listed["total"], 1)

    def test_report_metadata_has_no_pdf_binary_and_deletes(self) -> None:
        cols = {c["name"] for c in inspect(self.engine).get_columns("report_records")}
        self.assertNotIn("pdf_bytes", cols)
        self.assertNotIn("content", cols)
        self.assertNotIn("binary", cols)
        with self.Session() as db:
            rec = save_report_record(db, "SUP-095", "2026-Q4", True, "supplier_shutdown", 100.0, "test.pdf", owner_user_id=self.owner_id)
            self.assertIsNotNone(get_report_record(db, rec.id, owner_user_id=self.owner_id))
            listed = list_report_records(db, owner_user_id=self.owner_id)
            self.assertEqual(listed["total"], 1)
            self.assertFalse(listed["items"][0]["binary_stored"])
            self.assertTrue(delete_report_record(db, rec.id, owner_user_id=self.owner_id))
            self.assertIsNone(get_report_record(db, rec.id, owner_user_id=self.owner_id))

    def test_assistant_conversation_fk_cascade_delete(self) -> None:
        with self.Session() as db:
            conv = create_assistant_conversation(
                db,
                title="SUP-095 Check",
                messages=[
                    {"role": "user", "content": "What is SUP-095 risk?"},
                    {"role": "assistant", "content": "Synthetic estimate."},
                ],
                owner_user_id=self.owner_id,
            )
            self.assertEqual(list_assistant_conversations(db, owner_user_id=self.owner_id)["total"], 1)
            self.assertEqual(len(get_assistant_conversation(db, conv.id, owner_user_id=self.owner_id).messages), 2)
            # Delete conversation -> messages MUST cascade-delete
            self.assertTrue(delete_assistant_conversation(db, conv.id, owner_user_id=self.owner_id))
            remaining = db.execute(select(AssistantMessage)).scalars().all()
            self.assertEqual(len(remaining), 0)

    def test_transaction_rollback_on_invalid_fk(self) -> None:
        with self.Session() as db:
            bad_msg = AssistantMessage(
                conversation_id="00000000-0000-0000-0000-000000000000",
                role="user",
                content="orphan",
            )
            db.add(bad_msg)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()
            # Session remains usable after rollback
            self.assertEqual(db.execute(select(SimulationRun)).scalars().all(), [])
            self.assertEqual(db.execute(select(ReportRecord)).scalars().all(), [])


if __name__ == "__main__":
    unittest.main()
