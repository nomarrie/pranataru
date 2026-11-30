"""
Local development bootstrap for clone-fresh environments.

This creates a small Random Forest bootstrap artifact when the committed
repository has no model files yet. Full champion training is available through
`make train`.
"""

import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split

from app.config import settings
from app.paths import resolve_project_path
from training.generate_data import generate_training_data


def _status(score: float) -> str:
    if score <= 40:
        return "Rendah"
    if score <= 70:
        return "Sedang"
    return "Tinggi"


def _model_paths() -> tuple[Path, Path, Path]:
    model_path = resolve_project_path(settings.model_path)
    return model_path, model_path.with_name("metadata.pkl"), model_path.with_name("metadata.json")


def ensure_local_model() -> bool:
    """
    Ensure a usable local scoring model exists.

    Returns True when a new bootstrap model was created.
    """
    if not settings.auto_setup:
        print("[setup] Auto setup disabled (AI_AUTO_SETUP=false).")
        return False

    model_path, metadata_path, metadata_json_path = _model_paths()
    if model_path.exists() and metadata_path.exists():
        return False

    started = time.time()
    sample_count = settings.bootstrap_training_samples
    print("[setup] Scoring model artifacts missing; creating a bootstrap development model.")
    print(f"[setup] Samples: {sample_count}, trees: {settings.bootstrap_rf_estimators}")

    df = generate_training_data(sample_count)
    feature_cols = [c for c in df.columns if c not in ("score", "status")]
    x = df[feature_cols]
    y = df["score"]

    x_train, x_test, y_train, y_test = train_test_split(
        x,
        y,
        test_size=0.2,
        random_state=42,
    )

    model = RandomForestRegressor(
        n_estimators=settings.bootstrap_rf_estimators,
        max_depth=settings.bootstrap_rf_max_depth,
        min_samples_leaf=5,
        random_state=42,
        n_jobs=-1,
    )
    model.fit(x_train, y_train)

    y_pred = model.predict(x_test)
    mae = mean_absolute_error(y_test, y_pred)
    rmse = float(np.sqrt(mean_squared_error(y_test, y_pred)))
    r2 = r2_score(y_test, y_pred)
    importance = sorted(
        zip(feature_cols, model.feature_importances_),
        key=lambda item: item[1],
        reverse=True,
    )

    metadata = {
        "model_type": "RandomForestRegressor",
        "profile": "bootstrap-dev",
        "features": feature_cols,
        "n_estimators": settings.bootstrap_rf_estimators,
        "max_depth": settings.bootstrap_rf_max_depth,
        "min_samples_leaf": 5,
        "trained_at": pd.Timestamp.now().isoformat(),
        "training_samples": len(x_train),
        "test_samples": len(x_test),
        "data_sources": ["Synthetic bootstrap data"],
        "metrics": {
            "mae": round(float(mae), 3),
            "rmse": round(rmse, 3),
            "r2": round(float(r2), 3),
        },
        "feature_importance": {name: round(float(value), 4) for name, value in importance},
        "status_thresholds": {"Rendah": "0-40", "Sedang": "41-70", "Tinggi": "71-100"},
        "notes": (
            "Auto-generated for local development because model artifacts were missing. "
            "Run `make train` to create the full champion model."
        ),
    }

    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, model_path)
    joblib.dump(metadata, metadata_path)
    with metadata_json_path.open("w", encoding="utf-8") as output:
        json.dump(metadata, output, indent=2)

    elapsed = time.time() - started
    print(
        "[setup] Bootstrap scoring model ready "
        f"({elapsed:.1f}s, R2={metadata['metrics']['r2']}, MAE={metadata['metrics']['mae']})."
    )
    return True


def ensure_local_artifacts() -> None:
    ensure_local_model()
