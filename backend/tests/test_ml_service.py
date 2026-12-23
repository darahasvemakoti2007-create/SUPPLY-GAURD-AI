"""Unit tests for backend/app/services/ml_service.py."""

from __future__ import annotations

import math
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.ml_service import (  # noqa: E402
    ALL_FEATURES,
    CATEGORICAL_FEATURES,
    DEFAULT_DATA_DIR,
    FORBIDDEN_LEAKAGE_FIELDS,
    METADATA_EXCLUDED_FIELDS,
    NUMERIC_FEATURES,
    TEST_PERIODS,
    TRAIN_PERIODS,
    VAL_PERIODS,
    _load_labeled_splits,
    evaluate_risk_model,
    get_model_metadata,
    get_supplier_risk_explanation,
    predict_supplier_risk,
    train_risk_model,
)


class TestMLService(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = Path(tempfile.mkdtemp(prefix="supplyguard_ml_test_"))
        cls.metadata = train_risk_model(
            data_dir=DEFAULT_DATA_DIR,
            artifact_dir=cls.tmp_dir,
            random_state=42,
        )

    @classmethod
    def tearDownClass(cls) -> None:
        if cls.tmp_dir.exists():
            shutil.rmtree(cls.tmp_dir, ignore_errors=True)

    def test_exact_29_features_and_no_leakage(self) -> None:
        self.assertEqual(len(NUMERIC_FEATURES), 24)
        self.assertEqual(len(CATEGORICAL_FEATURES), 5)
        self.assertEqual(len(ALL_FEATURES), 29)
        feature_set = set(ALL_FEATURES)
        self.assertEqual(feature_set & FORBIDDEN_LEAKAGE_FIELDS, set())
        self.assertEqual(feature_set & METADATA_EXCLUDED_FIELDS, set())
        for f in feature_set:
            self.assertFalse(f.startswith("future_"))
            self.assertNotIn("latent", f)

    def test_temporal_split_correctness(self) -> None:
        train_df, val_df, test_df = _load_labeled_splits(DEFAULT_DATA_DIR)
        self.assertEqual(len(train_df), 840)
        self.assertEqual(len(val_df), 240)
        self.assertEqual(len(test_df), 240)
        self.assertEqual(set(train_df["feature_period_index"]), set(TRAIN_PERIODS))
        self.assertEqual(set(val_df["feature_period_index"]), set(VAL_PERIODS))
        self.assertEqual(set(test_df["feature_period_index"]), set(TEST_PERIODS))
        # Disjoint feature periods
        self.assertFalse(set(TRAIN_PERIODS) & set(VAL_PERIODS))
        self.assertFalse(set(VAL_PERIODS) & set(TEST_PERIODS))

    def test_training_and_artifacts_saved(self) -> None:
        self.assertTrue((self.tmp_dir / "risk_model.joblib").exists())
        self.assertTrue((self.tmp_dir / "model_metadata.json").exists())
        loaded_meta = get_model_metadata(self.tmp_dir)
        self.assertIn(
            loaded_meta["selected_model"],
            ("RandomForestClassifier", "HistGradientBoostingClassifier"),
        )
        self.assertTrue(loaded_meta["is_synthetic"])
        self.assertEqual(loaded_meta["data_origin"], "synthetic")

    def test_evaluation_metrics_valid(self) -> None:
        ev = evaluate_risk_model(data_dir=DEFAULT_DATA_DIR, artifact_dir=self.tmp_dir)
        for split_key in ("validation_metrics", "test_metrics"):
            m = ev[split_key]
            for metric in ("roc_auc", "pr_auc", "precision", "recall", "f1_score"):
                self.assertTrue(math.isfinite(m[metric]))
                self.assertGreaterEqual(m[metric], 0.0)
                self.assertLessEqual(m[metric], 1.0)
            cm = m["confusion_matrix"]
            self.assertEqual(cm["tn"] + cm["fp"] + cm["fn"] + cm["tp"], m["n_samples"])

    def test_prediction_probability_and_payload(self) -> None:
        pred = predict_supplier_risk("SUP-001", "2026-Q4", DEFAULT_DATA_DIR, self.tmp_dir)
        self.assertEqual(pred["supplier_id"], "SUP-001")
        self.assertEqual(pred["feature_period"], "2026-Q4")
        self.assertGreaterEqual(pred["risk_probability"], 0.0)
        self.assertLessEqual(pred["risk_probability"], 1.0)
        self.assertIn(pred["risk_category"], ("LOW", "MEDIUM", "HIGH"))
        self.assertEqual(len(pred["top_contributing_indicators"]), 5)
        self.assertIn("SYNTHETIC", pred["provenance_warning"].upper())

    def test_explanation_uses_actual_supplier_values(self) -> None:
        expl = get_supplier_risk_explanation("SUP-010", "2026-Q4", top_k=5, data_dir=DEFAULT_DATA_DIR, artifact_dir=self.tmp_dir)
        self.assertEqual(len(expl["top_contributing_indicators"]), 5)
        for item in expl["top_contributing_indicators"]:
            self.assertIn(item["feature"], NUMERIC_FEATURES)
            self.assertTrue(math.isfinite(item["actual_value"]))
            self.assertTrue(math.isfinite(item["z_score"]))
            self.assertIn("not causal", item["note"].lower())

    def test_invalid_supplier_and_period_errors(self) -> None:
        with self.assertRaises(KeyError):
            predict_supplier_risk("SUP-999", "2026-Q4", DEFAULT_DATA_DIR, self.tmp_dir)
        with self.assertRaises(ValueError):
            predict_supplier_risk("SUP-001", "2099-Q1", DEFAULT_DATA_DIR, self.tmp_dir)


if __name__ == "__main__":
    unittest.main()
