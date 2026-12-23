"""Unit tests for backend/app/services/simulation_service.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.graph_service import DEFAULT_DATA_DIR, load_supply_chain_graph  # noqa: E402
from app.services.simulation_service import run_cascading_simulation  # noqa: E402


class TestSimulationService(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.graph = load_supply_chain_graph(DEFAULT_DATA_DIR)

    def test_valid_supplier_sup095_shutdown(self) -> None:
        res = run_cascading_simulation(
            supplier_id="SUP-095",
            scenario_type="supplier_shutdown",
            severity=100.0,
            feature_period="2026-Q4",
            graph=self.graph,
        )
        self.assertEqual(res["failed_supplier"]["supplier_id"], "SUP-095")
        self.assertEqual(res["severity"], 100.0)
        self.assertGreater(res["entity_impact_counts"]["manufacturers"], 0)
        self.assertGreater(res["entity_impact_counts"]["products"], 0)
        self.assertEqual(
            res["total_affected_entities"],
            res["entity_impact_counts"]["suppliers"]
            + res["entity_impact_counts"]["manufacturers"]
            + res["entity_impact_counts"]["products"],
        )
        self.assertTrue(res["is_synthetic"])
        self.assertTrue(res["is_simulated"])
        self.assertEqual(res["data_origin"], "synthetic")
        self.assertGreater(len(res["assumptions_and_limitations"]), 0)
        self.assertIsNotNone(res["failed_supplier"]["period_context"])

    def test_severity_zero_produces_no_impact(self) -> None:
        res = run_cascading_simulation(
            supplier_id="SUP-095",
            severity=0.0,
            graph=self.graph,
        )
        self.assertEqual(res["total_affected_entities"], 0)
        self.assertEqual(res["affected_components"], [])
        self.assertEqual(res["criticality_impact_summary"]["overall_severity_band"], "NONE")
        self.assertEqual(res["criticality_impact_summary"]["peak_downstream_impact_pct"], 0.0)

    def test_deterministic_outputs(self) -> None:
        r1 = run_cascading_simulation("SUP-095", severity=75.0, graph=self.graph)
        r2 = run_cascading_simulation("SUP-095", severity=75.0, graph=self.graph)
        self.assertEqual(r1, r2)

    def test_invalid_supplier_and_boundaries(self) -> None:
        with self.assertRaises(KeyError):
            run_cascading_simulation("SUP-999", severity=80.0, graph=self.graph)
        with self.assertRaises(ValueError):
            run_cascading_simulation("MFG-001", severity=80.0, graph=self.graph)
        with self.assertRaises(ValueError):
            run_cascading_simulation("SUP-095", severity=-1.0, graph=self.graph)
        with self.assertRaises(ValueError):
            run_cascading_simulation("SUP-095", severity=101.0, graph=self.graph)
        with self.assertRaises(ValueError):
            run_cascading_simulation("SUP-095", scenario_type="invalid_mode", graph=self.graph)
        with self.assertRaises(ValueError):
            run_cascading_simulation("SUP-095", feature_period="2099-Q1", graph=self.graph)


if __name__ == "__main__":
    unittest.main()
