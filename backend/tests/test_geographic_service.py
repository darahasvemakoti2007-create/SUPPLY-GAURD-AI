"""Unit tests for backend/app/services/geographic_service.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.geographic_service import (  # noqa: E402
    _parse_valid_coords,
    get_geographic_summary,
    get_location_details,
    get_region_concentration,
    get_supplier_locations,
)


class TestGeographicService(unittest.TestCase):
    def test_all_supplier_locations_and_provenance(self) -> None:
        res = get_supplier_locations()
        self.assertEqual(res["count"], 120)
        self.assertEqual(res["invalid_coordinate_count"], 0)
        self.assertTrue(res["is_synthetic"])
        self.assertEqual(res["data_origin"], "synthetic")
        for s in res["suppliers"]:
            self.assertTrue(s["coordinates_valid"])
            self.assertTrue(-90.0 <= s["latitude"] <= 90.0)
            self.assertTrue(-180.0 <= s["longitude"] <= 180.0)
            self.assertTrue(s["is_synthetic"])

    def test_supplier_filtering_by_tier_region_and_risk(self) -> None:
        t1 = get_supplier_locations(tier=1)
        self.assertEqual(t1["count"], 30)
        self.assertTrue(all(s["tier"] == 1 for s in t1["suppliers"]))

        ea = get_supplier_locations(region="EAST_ASIA")
        self.assertGreater(ea["count"], 0)
        self.assertTrue(all(s["region_code"] == "EAST_ASIA" for s in ea["suppliers"]))

        high = get_supplier_locations(risk_level="HIGH")
        self.assertTrue(all(s["location_risk_level"] == "HIGH" for s in high["suppliers"]))

        with self.assertRaises(ValueError):
            get_supplier_locations(tier=9)
        with self.assertRaises(ValueError):
            get_supplier_locations(region="MARS")
        with self.assertRaises(ValueError):
            get_supplier_locations(risk_level="EXTREME")

    def test_coordinate_validation_helper(self) -> None:
        lat, lon, ok, err = _parse_valid_coords("31.24", "121.35")
        self.assertTrue(ok)
        self.assertIsNone(err)
        self.assertAlmostEqual(lat, 31.24)
        self.assertAlmostEqual(lon, 121.35)

        self.assertFalse(_parse_valid_coords("", "121.35")[2])
        self.assertFalse(_parse_valid_coords("95.0", "121.35")[2])
        self.assertFalse(_parse_valid_coords("31.0", "200.0")[2])
        self.assertFalse(_parse_valid_coords("abc", "121.35")[2])

    def test_region_aggregation_totals_match(self) -> None:
        res = get_region_concentration()
        self.assertEqual(res["total_suppliers"], 120)
        self.assertEqual(sum(r["supplier_count"] for r in res["regions"]), 120)
        self.assertAlmostEqual(sum(r["supplier_share_pct"] for r in res["regions"]), 100.0, places=1)
        self.assertTrue(res["is_synthetic"])

    def test_location_details_valid_and_missing(self) -> None:
        loc = get_location_details("LOC-001")
        self.assertEqual(loc["location_id"], "LOC-001")
        self.assertTrue(loc["coordinates_valid"])
        self.assertEqual(loc["supplier_count"], len(loc["suppliers"]))
        self.assertTrue(loc["is_synthetic"])

        with self.assertRaises(KeyError):
            get_location_details("LOC-999")

    def test_geographic_summary_fields(self) -> None:
        s = get_geographic_summary()
        self.assertEqual(s["total_locations"], 25)
        self.assertEqual(s["total_suppliers"], 120)
        self.assertEqual(s["total_manufacturers"], 12)
        self.assertEqual(s["invalid_coordinate_locations"], 0)
        self.assertIn("LOC-012", s["unused_location_ids"])
        self.assertTrue(s["is_synthetic"])


if __name__ == "__main__":
    unittest.main()
