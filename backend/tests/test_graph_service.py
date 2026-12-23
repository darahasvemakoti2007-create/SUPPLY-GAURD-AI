"""Unit tests for backend/app/services/graph_service.py."""

from __future__ import annotations

import csv
import json
import math
import sys
import unittest
from pathlib import Path

# Ensure backend/ is importable when running unittest from repo root
REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import networkx as nx  # noqa: E402

from app.services.graph_service import (  # noqa: E402
    DEFAULT_DATA_DIR,
    calculate_supplier_criticality,
    get_downstream_impact,
    get_graph_data,
    get_network_summary,
    get_supplier_dependencies,
    identify_single_points_of_failure,
    load_supply_chain_graph,
)


def _count_csv_rows(filename: str) -> int:
    with (DEFAULT_DATA_DIR / filename).open("r", encoding="utf-8", newline="") as f:
        return sum(1 for _ in csv.DictReader(f))


class TestGraphService(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.graph = load_supply_chain_graph(DEFAULT_DATA_DIR)

    def test_node_and_edge_counts_match_csvs(self) -> None:
        expected_nodes = (
            _count_csv_rows("suppliers.csv")
            + _count_csv_rows("manufacturers.csv")
            + _count_csv_rows("products.csv")
        )
        expected_edges = (
            _count_csv_rows("supply_dependencies.csv")
            + _count_csv_rows("product_bom.csv")
        )
        self.assertIsInstance(self.graph, nx.MultiDiGraph)
        self.assertEqual(self.graph.number_of_nodes(), expected_nodes)
        self.assertEqual(self.graph.number_of_edges(), expected_edges)

    def test_parallel_edges_preserved(self) -> None:
        summary = get_network_summary(self.graph)
        self.assertGreater(summary["parallel_edge_pairs"], 0)
        self.assertEqual(summary["edge_count"], 377)
        # Verify at least one (u, v) pair has >1 distinct edge key
        has_parallel = any(
            len(self.graph.get_edge_data(u, v)) > 1
            for u, v in self.graph.edges()
        )
        self.assertTrue(has_parallel)

    def test_graph_is_dag_no_cycles_or_isolates(self) -> None:
        self.assertTrue(nx.is_directed_acyclic_graph(self.graph))
        self.assertEqual(nx.number_of_selfloops(self.graph), 0)
        self.assertEqual(len(list(nx.isolates(self.graph))), 0)

    def test_all_10_products_reachable_from_tier3(self) -> None:
        tier3_nodes = [
            n for n, a in self.graph.nodes(data=True)
            if a.get("entity_type") == "supplier" and a.get("tier") == 3
        ]
        reachable_products = set()
        for sid in tier3_nodes:
            for desc in nx.descendants(self.graph, sid):
                if self.graph.nodes[desc].get("entity_type") == "product":
                    reachable_products.add(desc)
        all_products = {
            n for n, a in self.graph.nodes(data=True)
            if a.get("entity_type") == "product"
        }
        self.assertEqual(len(all_products), 10)
        self.assertEqual(reachable_products, all_products)

    def test_supplier_dependencies_query(self) -> None:
        deps = get_supplier_dependencies("SUP-050", self.graph)
        self.assertEqual(deps["supplier_id"], "SUP-050")
        self.assertEqual(deps["tier"], 2)
        self.assertGreater(deps["upstream_count"], 0)
        self.assertGreater(deps["downstream_count"], 0)
        self.assertEqual(deps["data_origin"], "synthetic")
        self.assertTrue(deps["is_synthetic"])

    def test_downstream_impact_tier3_reaches_downstream(self) -> None:
        # Pick a Tier 3 supplier with max reachability
        crit = calculate_supplier_criticality(self.graph)
        top_t3 = next(c for c in crit if c["tier"] == 3)
        impact = get_downstream_impact(top_t3["supplier_id"], self.graph)
        self.assertGreater(impact["affected_supplier_count"], 0)
        self.assertGreater(impact["affected_manufacturer_count"], 0)
        self.assertGreater(impact["affected_product_count"], 0)
        self.assertEqual(
            impact["total_downstream_nodes"],
            impact["affected_supplier_count"]
            + impact["affected_manufacturer_count"]
            + impact["affected_product_count"],
        )

    def test_single_points_of_failure_detection(self) -> None:
        spofs = identify_single_points_of_failure(self.graph, DEFAULT_DATA_DIR)
        self.assertGreater(len(spofs), 0)
        for spof in spofs:
            self.assertEqual(spof["pre_qualified_alternatives"], 0)
            self.assertTrue(spof["is_synthetic"])
            self.assertEqual(spof["data_origin"], "synthetic")

    def test_graph_serialization_json_compatible(self) -> None:
        payload = get_graph_data(self.graph)
        self.assertEqual(payload["metadata"]["node_count"], self.graph.number_of_nodes())
        self.assertEqual(payload["metadata"]["edge_count"], self.graph.number_of_edges())
        encoded = json.dumps(payload)
        decoded = json.loads(encoded)
        self.assertEqual(len(decoded["nodes"]), self.graph.number_of_nodes())
        self.assertEqual(len(decoded["edges"]), self.graph.number_of_edges())

    def test_criticality_scores_finite_and_bounded(self) -> None:
        scores = calculate_supplier_criticality(self.graph)
        self.assertEqual(len(scores), 120)
        for row in scores:
            s = row["criticality_score"]
            self.assertTrue(math.isfinite(s))
            self.assertGreaterEqual(s, 0.0)
            self.assertLessEqual(s, 1.0)
            self.assertGreaterEqual(row["criticality_score_100"], 0.0)
            self.assertLessEqual(row["criticality_score_100"], 100.0)

    def test_invalid_supplier_and_missing_dir_errors(self) -> None:
        with self.assertRaises(KeyError):
            get_supplier_dependencies("SUP-999", self.graph)
        with self.assertRaises(ValueError):
            get_downstream_impact("MFG-001", self.graph)
        with self.assertRaises(FileNotFoundError):
            load_supply_chain_graph(REPO_ROOT / "nonexistent_data_dir")


if __name__ == "__main__":
    unittest.main()
