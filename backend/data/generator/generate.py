"""CLI entrypoint to generate and validate all 11 synthetic SUPPLYGUARD AI datasets.

Usage:
    python backend/data/generator/generate.py --seed 42
"""

from __future__ import annotations

import argparse
import csv
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

# Ensure sibling modules import cleanly regardless of CWD
GENERATOR_DIR = Path(__file__).resolve().parent
if str(GENERATOR_DIR) not in sys.path:
    sys.path.insert(0, str(GENERATOR_DIR))

from config import DEFAULT_OUTPUT_DIR, DEFAULT_SEED, TABLE_COLUMNS
from network_builder import (
    generate_alternative_suppliers,
    generate_components,
    generate_locations,
    generate_manufacturers,
    generate_product_bom,
    generate_products,
    generate_suppliers,
    generate_supply_dependencies,
)
from panel_builder import generate_panel_and_labels
from validate import run_all_validations


def _write_csv(path: Path, columns: tuple[str, ...], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(columns), extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def generate_all(output_dir: Path, seed: int) -> dict[str, int]:
    """Generate all 11 synthetic CSV datasets deterministically."""
    import random

    rng = random.Random(seed)

    locations = generate_locations(rng)
    components = generate_components(rng)
    suppliers = generate_suppliers(rng, locations)
    manufacturers = generate_manufacturers(rng, locations)
    products = generate_products(rng)
    supply_dependencies = generate_supply_dependencies(rng, locations, suppliers, manufacturers, components)
    product_bom = generate_product_bom(rng, manufacturers, products, supply_dependencies)
    alternative_suppliers = generate_alternative_suppliers(rng, locations, suppliers, components, supply_dependencies)
    disruption_events, risk_indicators_history, supplier_risk_labels = generate_panel_and_labels(
        rng, locations, suppliers, components, supply_dependencies
    )

    datasets: dict[str, list[dict[str, Any]]] = {
        "locations": locations,
        "suppliers": suppliers,
        "manufacturers": manufacturers,
        "components": components,
        "products": products,
        "supply_dependencies": supply_dependencies,
        "product_bom": product_bom,
        "alternative_suppliers": alternative_suppliers,
        "risk_indicators_history": risk_indicators_history,
        "disruption_events": disruption_events,
        "supplier_risk_labels": supplier_risk_labels,
    }

    counts: dict[str, int] = {}
    for name, rows in datasets.items():
        _write_csv(output_dir / f"{name}.csv", TABLE_COLUMNS[name], rows)
        counts[name] = len(rows)
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description="SUPPLYGUARD AI synthetic dataset generator")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help="Random seed (default: 42)")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Destination folder for the 11 CSV files",
    )
    parser.add_argument(
        "--skip-repro",
        action="store_true",
        help="Skip second-run SHA-256 reproducibility verification",
    )
    args = parser.parse_args()

    out_dir: Path = args.output_dir.resolve()
    print(f"[SUPPLYGUARD AI] Generating 100% synthetic datasets (seed={args.seed}) -> {out_dir}")
    counts = generate_all(out_dir, args.seed)
    print("\nRow counts:")
    total = 0
    for name, cnt in counts.items():
        print(f"  - {name}.csv: {cnt}")
        total += cnt
    print(f"  TOTAL: {total} rows\n")

    repro_dir: Path | None = None
    try:
        if not args.skip_repro:
            repro_dir = Path(tempfile.mkdtemp(prefix="supplyguard_repro_"))
            generate_all(repro_dir, args.seed)
        results = run_all_validations(out_dir, repro_compare_dir=repro_dir)
    finally:
        if repro_dir is not None and repro_dir.exists():
            shutil.rmtree(repro_dir, ignore_errors=True)

    print("Validation results:")
    failed = 0
    for r in results:
        print(f"  [{r['status']}] {r['id']:02d}. {r['name']} — {r['detail']}")
        if r["status"] != "PASS":
            failed += 1

    print(f"\nSummary: {len(results) - failed}/{len(results)} checks PASSED.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
