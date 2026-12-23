"""Unit tests for backend/app/services/recommendation_service.py."""

from __future__ import annotations

import csv
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.graph_service import DEFAULT_DATA_DIR  # noqa: E402
from app.services.recommendation_service import recommend_alternative_suppliers  # noqa: E402


class TestRecommendationService(unittest.TestCase):
    def test_valid_supplier_and_component(self) -> None:
        res = recommend_alternative_suppliers("SUP-095", component_id="CMP-049", top_k=5)
        self.assertEqual(res["primary_supplier"]["supplier_id"], "SUP-095")
        self.assertGreater(res["total_candidates_found"], 0)
        self.assertTrue(res["is_synthetic"])
        self.assertEqual(res["data_origin"], "synthetic")
        for rec in res["recommendations"]:
            self.assertNotEqual(rec["candidate_supplier_id"], "SUP-095")
            self.assertEqual(rec["component_id"], "CMP-049")
            self.assertGreaterEqual(rec["suitability_score_100"], 0.0)
            self.assertLessEqual(rec["suitability_score_100"], 100.0)
            self.assertAlmostEqual(
                sum(rec["score_breakdown"].values()),
                rec["suitability_score_100"],
                places=1,
            )

    def test_qualification_status_not_assumed_ready(self) -> None:
        res = recommend_alternative_suppliers("SUP-095", component_id="CMP-049", top_k=5)
        for rec in res["recommendations"]:
            if rec["qualification_status"] != "PRE_QUALIFIED":
                self.assertFalse(rec["is_production_ready"])
                self.assertTrue(any("not production-ready" in t.lower() or "unqualified" in t.lower() for t in rec["trade_offs"]))
            else:
                self.assertTrue(rec["is_production_ready"])

    def test_no_available_alternatives_returns_clear_message(self) -> None:
        # SUP-095 does not have CMP-001 alternatives
        res = recommend_alternative_suppliers("SUP-095", component_id="CMP-001", top_k=5)
        self.assertEqual(res["total_candidates_found"], 0)
        self.assertEqual(res["recommendations"], [])
        self.assertIn("no compatible alternative", res["message"].lower())

    def test_ranking_is_deterministic(self) -> None:
        r1 = recommend_alternative_suppliers("SUP-095", top_k=5)
        r2 = recommend_alternative_suppliers("SUP-095", top_k=5)
        self.assertEqual(r1, r2)

    def test_top_k_boundaries_and_invalid_inputs(self) -> None:
        with (DEFAULT_DATA_DIR / "alternative_suppliers.csv").open("r", encoding="utf-8") as f:
            first_alt = next(csv.DictReader(f))
        r1 = recommend_alternative_suppliers(first_alt["primary_supplier_id"], top_k=1)
        self.assertEqual(len(r1["recommendations"]), 1)

        with self.assertRaises(KeyError):
            recommend_alternative_suppliers("SUP-999")
        with self.assertRaises(KeyError):
            recommend_alternative_suppliers("SUP-095", component_id="CMP-999")
        with self.assertRaises(ValueError):
            recommend_alternative_suppliers("SUP-095", top_k=0)
        with self.assertRaises(ValueError):
            recommend_alternative_suppliers("SUP-095", top_k=21)


if __name__ == "__main__":
    unittest.main()
