"""Scikit-learn supplier risk prediction engine for SUPPLYGUARD AI.

Predicts ``high_risk_next_period`` (0/1) for quarter ``t + 1`` using strictly
historical features measured as of quarter ``t``.

IMPORTANT:
- Trained exclusively on 100% synthetic data (``data_origin = "synthetic"``).
- Metrics reflect synthetic evaluation only and MUST NOT be claimed as
  real-world predictive accuracy.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

# Paths relative to <repo_root>/backend/app/services/ml_service.py
BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = BACKEND_DIR / "data" / "synthetic"
DEFAULT_ARTIFACT_DIR = BACKEND_DIR / "ml"

MODEL_VERSION = "v1.0.0-synthetic"
PROVENANCE_WARNING = (
    "SYNTHETIC DEMO DATA ONLY: Model trained and evaluated on 100% synthetic records. "
    "Predictions and metrics do not represent real-world companies or accuracy."
)

# Exact 29 features matching docs/dataset-schema.md Section 6.3 & generator/config.py
NUMERIC_FEATURES: tuple[str, ...] = (
    "financial_stability_score",
    "debt_to_equity_ratio",
    "geopolitical_exposure_score",
    "geographic_risk_score",
    "on_time_delivery_rate_pct",
    "order_fill_rate_pct",
    "defect_rate_ppm",
    "quality_audit_score",
    "capacity_utilization_pct",
    "lead_time_mean_days",
    "lead_time_std_days",
    "lead_time_cv",
    "upstream_single_source_ratio",
    "outgoing_single_source_share",
    "dependent_downstream_count",
    "inventory_coverage_days",
    "prior_disruption_count_2q",
    "years_operating",
    "certifications_count",
    "max_monthly_capacity_units",
    "is_critical_tier",
    "natural_disaster_risk_index",
    "port_congestion_baseline",
    "infrastructure_quality_score",
)

CATEGORICAL_FEATURES: tuple[str, ...] = (
    "tier",
    "specialty_category",
    "company_size_band",
    "region_code",
    "trade_corridor_group",
)

ALL_FEATURES: tuple[str, ...] = NUMERIC_FEATURES + CATEGORICAL_FEATURES
TARGET_COLUMN = "high_risk_next_period"

FORBIDDEN_LEAKAGE_FIELDS: frozenset[str] = frozenset({
    "future_disruption_occurred",
    "future_otd_drop_severe",
    "future_lead_time_spike",
    "generation_latent_prob",
    "high_risk_next_period",
    "risk_label_tier",
})

METADATA_EXCLUDED_FIELDS: frozenset[str] = frozenset({
    "supplier_id",
    "supplier_name",
    "record_id",
    "label_id",
    "period_id",
    "feature_period_id",
    "target_period_id",
    "primary_location_id",
    "data_origin",
    "is_synthetic",
})

# Temporal split definitions (by feature_period_index)
TRAIN_PERIODS: tuple[int, ...] = tuple(range(1, 8))   # 2024-Q1 .. 2025-Q3 (840 rows)
VAL_PERIODS: tuple[int, ...] = (8, 9)                 # 2025-Q4 .. 2026-Q1 (240 rows)
TEST_PERIODS: tuple[int, ...] = (10, 11)              # 2026-Q2 .. 2026-Q3 (240 rows)
INFERENCE_PERIOD: int = 12                            # 2026-Q4 (120 rows, unlabeled)

MODEL_FILE = "risk_model.joblib"
METADATA_FILE = "model_metadata.json"

PERIOD_TO_NEXT = {
    "2024-Q1": "2024-Q2",
    "2024-Q2": "2024-Q3",
    "2024-Q3": "2024-Q4",
    "2024-Q4": "2025-Q1",
    "2025-Q1": "2025-Q2",
    "2025-Q2": "2025-Q3",
    "2025-Q3": "2025-Q4",
    "2025-Q4": "2026-Q1",
    "2026-Q1": "2026-Q2",
    "2026-Q2": "2026-Q3",
    "2026-Q3": "2026-Q4",
    "2026-Q4": "2027-Q1 (unobserved forward forecast)",
}

# Direction where higher risk is statistically expected in synthetic data (association only)
HIGHER_IS_RISKIER: dict[str, bool] = {
    "financial_stability_score": False,
    "debt_to_equity_ratio": True,
    "geopolitical_exposure_score": True,
    "geographic_risk_score": True,
    "on_time_delivery_rate_pct": False,
    "order_fill_rate_pct": False,
    "defect_rate_ppm": True,
    "quality_audit_score": False,
    "capacity_utilization_pct": True,
    "lead_time_mean_days": True,
    "lead_time_std_days": True,
    "lead_time_cv": True,
    "upstream_single_source_ratio": True,
    "outgoing_single_source_share": True,
    "dependent_downstream_count": True,
    "inventory_coverage_days": False,
    "prior_disruption_count_2q": True,
    "years_operating": False,
    "certifications_count": False,
    "max_monthly_capacity_units": False,
    "is_critical_tier": True,
    "natural_disaster_risk_index": True,
    "port_congestion_baseline": True,
    "infrastructure_quality_score": False,
}


def _assert_no_leakage(columns: list[str] | tuple[str, ...]) -> None:
    col_set = set(columns)
    overlap = col_set & (FORBIDDEN_LEAKAGE_FIELDS | METADATA_EXCLUDED_FIELDS)
    if overlap:
        raise ValueError(f"Leakage check failed: forbidden columns in feature set: {sorted(overlap)}")
    bad_prefix = {c for c in col_set if c.startswith("future_") or "target_" in c or "latent" in c}
    if bad_prefix:
        raise ValueError(f"Leakage check failed: future/target/latent columns detected: {sorted(bad_prefix)}")
    if col_set != set(ALL_FEATURES):
        missing = sorted(set(ALL_FEATURES) - col_set)
        extra = sorted(col_set - set(ALL_FEATURES))
        raise ValueError(f"Feature list mismatch. Missing={missing}, Extra={extra}")


def _to_float_bool(series: pd.Series) -> pd.Series:
    if series.dtype == bool:
        return series.astype(float)
    return series.map(lambda x: 1.0 if str(x).strip().lower() == "true" else 0.0)


def _load_feature_dataframe(data_dir: Path | str = DEFAULT_DATA_DIR) -> pd.DataFrame:
    """Join risk_indicators_history (t) with static suppliers & locations."""
    d = Path(data_dir)
    for fn in ("risk_indicators_history.csv", "suppliers.csv", "locations.csv"):
        if not (d / fn).exists():
            raise FileNotFoundError(f"Required dataset file missing: {d / fn}")

    hist = pd.read_csv(d / "risk_indicators_history.csv")
    sups = pd.read_csv(d / "suppliers.csv")
    locs = pd.read_csv(d / "locations.csv")

    sup_cols = [
        "supplier_id",
        "primary_location_id",
        "tier",
        "specialty_category",
        "company_size_band",
        "years_operating",
        "certifications_count",
        "max_monthly_capacity_units",
        "is_critical_tier",
    ]
    loc_cols = [
        "location_id",
        "region_code",
        "trade_corridor_group",
        "natural_disaster_risk_index",
        "port_congestion_baseline",
        "infrastructure_quality_score",
    ]

    df = hist.merge(sups[sup_cols], on="supplier_id", how="left")
    df = df.merge(locs[loc_cols], left_on="primary_location_id", right_on="location_id", how="left")
    df["is_critical_tier"] = _to_float_bool(df["is_critical_tier"])
    df["tier"] = df["tier"].astype(str)
    return df


def _load_labeled_splits(
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return strictly non-overlapping temporal (train, val, test) DataFrames."""
    d = Path(data_dir)
    if not (d / "supplier_risk_labels.csv").exists():
        raise FileNotFoundError(f"Required labels file missing: {d / 'supplier_risk_labels.csv'}")

    features_df = _load_feature_dataframe(d)
    labels_df = pd.read_csv(d / "supplier_risk_labels.csv")

    merged = labels_df[["supplier_id", "feature_period_index", "feature_period_id", "target_period_index", TARGET_COLUMN]].merge(
        features_df,
        left_on=["supplier_id", "feature_period_index"],
        right_on=["supplier_id", "period_index"],
        how="inner",
        validate="one_to_one",
    )

    if len(merged) != len(labels_df):
        raise ValueError(
            f"Temporal join mismatch: merged {len(merged)} rows vs {len(labels_df)} label rows."
        )
    if not (merged["target_period_index"] == merged["feature_period_index"] + 1).all():
        raise ValueError("Temporal alignment check failed: target_period_index != feature_period_index + 1")

    train_df = merged[merged["feature_period_index"].isin(TRAIN_PERIODS)].copy().reset_index(drop=True)
    val_df = merged[merged["feature_period_index"].isin(VAL_PERIODS)].copy().reset_index(drop=True)
    test_df = merged[merged["feature_period_index"].isin(TEST_PERIODS)].copy().reset_index(drop=True)

    # Verify zero overlap in feature_period_index across splits
    tp = set(train_df["feature_period_index"])
    vp = set(val_df["feature_period_index"])
    ep = set(test_df["feature_period_index"])
    if (tp & vp) or (tp & ep) or (vp & ep):
        raise ValueError("Temporal split overlap detected!")

    return train_df, val_df, test_df


def _build_preprocessor() -> ColumnTransformer:
    numeric_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("scaler", StandardScaler()),
    ])
    categorical_pipe = Pipeline([
        ("imputer", SimpleImputer(strategy="most_frequent")),
        ("encoder", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ])
    return ColumnTransformer(
        transformers=[
            ("num", numeric_pipe, list(NUMERIC_FEATURES)),
            ("cat", categorical_pipe, list(CATEGORICAL_FEATURES)),
        ],
        remainder="drop",
    )


def _compute_metrics(y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.50) -> dict[str, Any]:
    y_pred = (y_prob >= threshold).astype(int)
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = (int(cm[0, 0]), int(cm[0, 1]), int(cm[1, 0]), int(cm[1, 1]))
    roc = float(roc_auc_score(y_true, y_prob)) if len(np.unique(y_true)) > 1 else 0.5
    pr_auc = float(average_precision_score(y_true, y_prob)) if len(np.unique(y_true)) > 1 else 0.0
    return {
        "n_samples": int(len(y_true)),
        "positive_count": int(np.sum(y_true)),
        "negative_count": int(len(y_true) - np.sum(y_true)),
        "positive_rate": round(float(np.mean(y_true)), 4),
        "threshold": threshold,
        "roc_auc": round(roc, 4),
        "pr_auc": round(pr_auc, 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
    }


def _risk_category(prob: float) -> str:
    if prob >= 0.60:
        return "HIGH"
    if prob >= 0.35:
        return "MEDIUM"
    return "LOW"


def _select_model(val_results: dict[str, dict[str, Any]]) -> tuple[str, str]:
    """Select winning model using validation metrics: prioritize recall with reasonable precision."""
    candidates = ("RandomForestClassifier", "HistGradientBoostingClassifier")
    precision_floor = 0.25
    baseline_auc = val_results["MajorityBaseline"]["roc_auc"]

    eligible = [
        name for name in candidates
        if val_results[name]["precision"] >= precision_floor
        and val_results[name]["roc_auc"] > baseline_auc
    ]
    if eligible:
        chosen = max(
            eligible,
            key=lambda n: (
                val_results[n]["recall"],
                val_results[n]["f1_score"],
                val_results[n]["roc_auc"],
            ),
        )
        reason = (
            f"Selected on validation set: highest recall ({val_results[chosen]['recall']:.4f}) "
            f"among candidates with precision >= {precision_floor:.2f} and ROC-AUC > baseline ({baseline_auc:.4f})."
        )
        return chosen, reason

    chosen = max(
        candidates,
        key=lambda n: (val_results[n]["f1_score"], val_results[n]["roc_auc"]),
    )
    reason = (
        f"Fallback selection on validation set: no candidate met precision >= {precision_floor:.2f}; "
        f"picked highest F1 ({val_results[chosen]['f1_score']:.4f})."
    )
    return chosen, reason


def train_risk_model(
    data_dir: Path | str = DEFAULT_DATA_DIR,
    artifact_dir: Path | str = DEFAULT_ARTIFACT_DIR,
    random_state: int = 42,
) -> dict[str, Any]:
    """Train, compare on validation, evaluate winner on untouched test, and save artifacts."""
    _assert_no_leakage(list(ALL_FEATURES))
    train_df, val_df, test_df = _load_labeled_splits(data_dir)

    X_train = train_df[list(ALL_FEATURES)]
    y_train = train_df[TARGET_COLUMN].astype(int).to_numpy()
    X_val = val_df[list(ALL_FEATURES)]
    y_val = val_df[TARGET_COLUMN].astype(int).to_numpy()
    X_test = test_df[list(ALL_FEATURES)]
    y_test = test_df[TARGET_COLUMN].astype(int).to_numpy()

    # Candidate pipelines (preprocessing fitted STRICTLY on X_train)
    models: dict[str, Pipeline] = {
        "MajorityBaseline": Pipeline([
            ("preprocessor", _build_preprocessor()),
            ("classifier", DummyClassifier(strategy="most_frequent")),
        ]),
        "RandomForestClassifier": Pipeline([
            ("preprocessor", _build_preprocessor()),
            ("classifier", RandomForestClassifier(
                n_estimators=250,
                max_depth=8,
                min_samples_leaf=4,
                class_weight="balanced",
                random_state=random_state,
            )),
        ]),
        "HistGradientBoostingClassifier": Pipeline([
            ("preprocessor", _build_preprocessor()),
            ("classifier", HistGradientBoostingClassifier(
                max_iter=150,
                learning_rate=0.05,
                max_depth=4,
                min_samples_leaf=15,
                l2_regularization=1.0,
                class_weight="balanced",
                random_state=random_state,
            )),
        ]),
    }

    train_metrics: dict[str, dict[str, Any]] = {}
    val_metrics: dict[str, dict[str, Any]] = {}
    for name, pipe in models.items():
        pipe.fit(X_train, y_train)
        p_train = pipe.predict_proba(X_train)[:, 1]
        p_val = pipe.predict_proba(X_val)[:, 1]
        train_metrics[name] = _compute_metrics(y_train, p_train)
        val_metrics[name] = _compute_metrics(y_val, p_val)

    selected_name, selection_reason = _select_model(val_metrics)
    selected_pipe = models[selected_name]

    # Final evaluation on UNTOUCHED test set (single run after selection)
    p_test = selected_pipe.predict_proba(X_test)[:, 1]
    test_metrics = _compute_metrics(y_test, p_test)

    # Global permutation importance computed on validation set
    perm = permutation_importance(
        selected_pipe,
        X_val,
        y_val,
        n_repeats=10,
        scoring="roc_auc",
        random_state=random_state,
    )
    feature_importances = sorted(
        [
            {
                "feature": feat,
                "importance_mean": round(float(perm.importances_mean[i]), 5),
                "importance_std": round(float(perm.importances_std[i]), 5),
            }
            for i, feat in enumerate(ALL_FEATURES)
        ],
        key=lambda x: x["importance_mean"],
        reverse=True,
    )

    # Store training-split numeric stats for grounded supplier-specific explanations
    train_numeric_stats: dict[str, dict[str, float]] = {}
    for col in NUMERIC_FEATURES:
        vals = X_train[col].astype(float)
        std = float(vals.std(ddof=0))
        train_numeric_stats[col] = {
            "mean": round(float(vals.mean()), 4),
            "std": round(std if std > 1e-9 else 1.0, 4),
        }

    # Persist artifacts
    out_dir = Path(artifact_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(selected_pipe, out_dir / MODEL_FILE)

    metadata: dict[str, Any] = {
        "model_version": MODEL_VERSION,
        "selected_model": selected_name,
        "selection_reason": selection_reason,
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "random_state": random_state,
        "target_column": TARGET_COLUMN,
        "feature_count": len(ALL_FEATURES),
        "numeric_features": list(NUMERIC_FEATURES),
        "categorical_features": list(CATEGORICAL_FEATURES),
        "forbidden_leakage_fields": sorted(FORBIDDEN_LEAKAGE_FIELDS),
        "splits": {
            "train_feature_periods": list(TRAIN_PERIODS),
            "train_rows": int(len(train_df)),
            "val_feature_periods": list(VAL_PERIODS),
            "val_rows": int(len(val_df)),
            "test_feature_periods": list(TEST_PERIODS),
            "test_rows": int(len(test_df)),
            "inference_period": INFERENCE_PERIOD,
        },
        "train_metrics": train_metrics,
        "validation_metrics": val_metrics,
        "test_metrics_selected_model": test_metrics,
        "feature_importances": feature_importances,
        "train_numeric_stats": train_numeric_stats,
        "data_origin": "synthetic",
        "is_synthetic": True,
        "provenance_warning": PROVENANCE_WARNING,
    }
    (out_dir / METADATA_FILE).write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


def get_model_metadata(artifact_dir: Path | str = DEFAULT_ARTIFACT_DIR) -> dict[str, Any]:
    """Load saved model metadata JSON."""
    meta_path = Path(artifact_dir) / METADATA_FILE
    if not meta_path.exists():
        raise FileNotFoundError(
            f"Model metadata not found at {meta_path}. Run train_risk_model() first."
        )
    return json.loads(meta_path.read_text(encoding="utf-8"))


def _load_model_pipeline(artifact_dir: Path | str = DEFAULT_ARTIFACT_DIR) -> Pipeline:
    model_path = Path(artifact_dir) / MODEL_FILE
    if not model_path.exists():
        raise FileNotFoundError(
            f"Trained model artifact not found at {model_path}. Run train_risk_model() first."
        )
    return joblib.load(model_path)


def evaluate_risk_model(
    model_pipeline: Pipeline | None = None,
    data_dir: Path | str = DEFAULT_DATA_DIR,
    artifact_dir: Path | str = DEFAULT_ARTIFACT_DIR,
) -> dict[str, Any]:
    """Evaluate a saved (or supplied) model pipeline on validation and untouched test splits."""
    pipe = model_pipeline if model_pipeline is not None else _load_model_pipeline(artifact_dir)
    _, val_df, test_df = _load_labeled_splits(data_dir)

    X_val = val_df[list(ALL_FEATURES)]
    y_val = val_df[TARGET_COLUMN].astype(int).to_numpy()
    X_test = test_df[list(ALL_FEATURES)]
    y_test = test_df[TARGET_COLUMN].astype(int).to_numpy()

    return {
        "model_version": MODEL_VERSION,
        "validation_metrics": _compute_metrics(y_val, pipe.predict_proba(X_val)[:, 1]),
        "test_metrics": _compute_metrics(y_test, pipe.predict_proba(X_test)[:, 1]),
        "data_origin": "synthetic",
        "is_synthetic": True,
        "provenance_warning": PROVENANCE_WARNING,
    }


def _get_supplier_feature_row(
    supplier_id: str,
    feature_period: str,
    data_dir: Path | str = DEFAULT_DATA_DIR,
) -> pd.DataFrame:
    df = _load_feature_dataframe(data_dir)
    if supplier_id not in set(df["supplier_id"]):
        raise KeyError(f"Supplier ID not found: {supplier_id}")
    if feature_period not in set(df["period_id"]):
        raise ValueError(
            f"Invalid feature_period '{feature_period}'. Valid periods: {sorted(df['period_id'].unique())}"
        )
    row = df[(df["supplier_id"] == supplier_id) & (df["period_id"] == feature_period)]
    if row.empty:
        raise KeyError(f"No feature record for supplier={supplier_id}, period={feature_period}")
    return row.iloc[[0]]


def get_supplier_risk_explanation(
    supplier_id: str,
    feature_period: str = "2026-Q4",
    top_k: int = 5,
    data_dir: Path | str = DEFAULT_DATA_DIR,
    artifact_dir: Path | str = DEFAULT_ARTIFACT_DIR,
) -> dict[str, Any]:
    """Return grounded local feature deviations weighted by global permutation importance.

    Reports statistical associations relative to the training-set distribution;
    does NOT claim causality.
    """
    metadata = get_model_metadata(artifact_dir)
    row_df = _get_supplier_feature_row(supplier_id, feature_period, data_dir)
    row = row_df.iloc[0]

    imp_map = {
        item["feature"]: float(item["importance_mean"])
        for item in metadata["feature_importances"]
    }
    stats = metadata["train_numeric_stats"]

    items: list[dict[str, Any]] = []
    for feat in NUMERIC_FEATURES:
        val = float(row[feat])
        mean = float(stats[feat]["mean"])
        std = float(stats[feat]["std"])
        z = (val - mean) / std if std > 1e-9 else 0.0
        higher_risky = HIGHER_IS_RISKIER.get(feat, True)
        risk_direction = "ELEVATED" if (z > 0.25 and higher_risky) or (z < -0.25 and not higher_risky) else (
            "FAVORABLE" if (z < -0.25 and higher_risky) or (z > 0.25 and not higher_risky) else "NEAR_BASELINE"
        )
        g_imp = max(0.0, imp_map.get(feat, 0.0))
        # Rank by global importance weighted with how far actual value departs from train baseline
        score = (abs(z) * (g_imp + 0.005))
        items.append({
            "feature": feat,
            "actual_value": round(val, 4),
            "training_mean": round(mean, 4),
            "z_score": round(z, 3),
            "global_importance": round(imp_map.get(feat, 0.0), 5),
            "relative_signal": risk_direction,
            "_rank_score": score,
            "note": (
                f"{feat} is {val:.2f} (train mean {mean:.2f}, z={z:+.2f}); "
                f"statistically {risk_direction.lower().replace('_', ' ')} relative to baseline (not causal)."
            ),
        })

    items.sort(key=lambda x: x["_rank_score"], reverse=True)
    top_items = []
    for item in items[:top_k]:
        cleaned = {k: v for k, v in item.items() if k != "_rank_score"}
        top_items.append(cleaned)

    return {
        "supplier_id": supplier_id,
        "feature_period": feature_period,
        "prediction_period": PERIOD_TO_NEXT.get(feature_period, "unknown"),
        "top_contributing_indicators": top_items,
        "method": "global_permutation_importance_x_training_z_score",
        "model_version": metadata["model_version"],
        "data_origin": "synthetic",
        "is_synthetic": True,
        "provenance_warning": PROVENANCE_WARNING,
    }


def predict_supplier_risk(
    supplier_id: str,
    feature_period: str = "2026-Q4",
    data_dir: Path | str = DEFAULT_DATA_DIR,
    artifact_dir: Path | str = DEFAULT_ARTIFACT_DIR,
) -> dict[str, Any]:
    """Predict next-quarter high-risk probability for a single supplier."""
    pipe = _load_model_pipeline(artifact_dir)
    metadata = get_model_metadata(artifact_dir)
    row_df = _get_supplier_feature_row(supplier_id, feature_period, data_dir)

    X = row_df[list(ALL_FEATURES)]
    prob = float(pipe.predict_proba(X)[0, 1])
    if not math.isfinite(prob) or not (0.0 <= prob <= 1.0):
        raise ValueError(f"Invalid predicted probability: {prob}")

    explanation = get_supplier_risk_explanation(
        supplier_id=supplier_id,
        feature_period=feature_period,
        top_k=5,
        data_dir=data_dir,
        artifact_dir=artifact_dir,
    )

    return {
        "supplier_id": supplier_id,
        "feature_period": feature_period,
        "prediction_period": PERIOD_TO_NEXT.get(feature_period, "unknown"),
        "risk_probability": round(prob, 4),
        "risk_category": _risk_category(prob),
        "top_contributing_indicators": explanation["top_contributing_indicators"],
        "selected_model": metadata["selected_model"],
        "model_version": metadata["model_version"],
        "data_origin": "synthetic",
        "is_synthetic": True,
        "provenance_warning": PROVENANCE_WARNING,
    }


def predict_all_suppliers_risk(
    feature_period: str = "2026-Q4",
    data_dir: Path | str = DEFAULT_DATA_DIR,
    artifact_dir: Path | str = DEFAULT_ARTIFACT_DIR,
) -> dict[str, dict[str, Any]]:
    """Batch-predict next-quarter high-risk probabilities for all suppliers in a period.

    Loads the model artifact and feature dataframe once so directory views remain fast
    while reusing the exact same trained pipeline and category thresholds.
    """
    pipe = _load_model_pipeline(artifact_dir)
    df = _load_feature_dataframe(data_dir)
    if feature_period not in set(df["period_id"]):
        raise ValueError(
            f"Invalid feature_period '{feature_period}'. Valid periods: {sorted(df['period_id'].unique())}"
        )
    period_df = df[df["period_id"] == feature_period]
    if period_df.empty:
        return {}
    probs = pipe.predict_proba(period_df[list(ALL_FEATURES)])[:, 1]
    out: dict[str, dict[str, Any]] = {}
    for sup_id, prob in zip(period_df["supplier_id"].astype(str), probs):
        p = float(prob)
        if not math.isfinite(p) or not (0.0 <= p <= 1.0):
            continue
        out[sup_id] = {
            "risk_probability": round(p, 4),
            "risk_category": _risk_category(p),
            "feature_period": feature_period,
            "prediction_period": PERIOD_TO_NEXT.get(feature_period, "unknown"),
        }
    return out
