"""
Train and select the best tabular scorer for Green Priority Score.

This keeps the runtime contract unchanged:
- best model is saved to app/models/model.pkl
- metadata is saved to app/models/metadata.pkl and metadata.json
- full comparison is saved to app/models/leaderboard.json

The current candidate set uses scikit-learn only, so it works on a fresh setup.
Optional LightGBM/CatBoost/XGBoost can be added later without changing the
predictor API.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import (
    ExtraTreesRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split

from generate_data import generate_training_data


SEED = 42
TEST_SIZE = 0.2
DATA_PATH = Path(__file__).parent.parent / "data" / "synthetic_training.csv"
MODEL_DIR = Path(__file__).parent.parent / "app" / "models"


def _status(score: float) -> str:
    if score <= 40:
        return "Rendah"
    if score <= 70:
        return "Sedang"
    return "Tinggi"


def _load_or_generate_data(samples: int | None) -> pd.DataFrame:
    if samples:
        print(f"Generating synthetic training data: {samples} samples")
        return generate_training_data(samples)
    if DATA_PATH.exists():
        print(f"Loading training data: {DATA_PATH}")
        return pd.read_csv(DATA_PATH)
    print("Training CSV missing; generating 100000 synthetic samples")
    return generate_training_data(100_000)


def _candidate_models() -> dict[str, object]:
    return {
        "HistGradientBoostingRegressor": HistGradientBoostingRegressor(
            max_iter=300,
            learning_rate=0.06,
            max_leaf_nodes=31,
            l2_regularization=0.03,
            random_state=SEED,
        ),
        "RandomForestRegressor": RandomForestRegressor(
            n_estimators=240,
            max_depth=16,
            min_samples_leaf=4,
            random_state=SEED,
            n_jobs=-1,
        ),
        "ExtraTreesRegressor": ExtraTreesRegressor(
            n_estimators=240,
            max_depth=18,
            min_samples_leaf=3,
            random_state=SEED,
            n_jobs=-1,
        ),
    }


def _evaluate(model, x_test, y_test) -> dict:
    pred = model.predict(x_test)
    mae = mean_absolute_error(y_test, pred)
    rmse = float(np.sqrt(mean_squared_error(y_test, pred)))
    r2 = r2_score(y_test, pred)
    exact_bucket = np.mean([_status(a) == _status(p) for a, p in zip(y_test, pred)])
    high_recall_den = sum(_status(v) == "Tinggi" for v in y_test)
    high_recall = 0.0
    if high_recall_den:
        high_recall = sum(_status(a) == "Tinggi" and _status(p) == "Tinggi" for a, p in zip(y_test, pred)) / high_recall_den
    return {
        "mae": round(float(mae), 3),
        "rmse": round(rmse, 3),
        "r2": round(float(r2), 3),
        "status_accuracy": round(float(exact_bucket), 3),
        "high_priority_recall": round(float(high_recall), 3),
    }


def _feature_importance(model, x_test, y_test, feature_cols: list[str]) -> dict[str, float]:
    if hasattr(model, "feature_importances_"):
        values = getattr(model, "feature_importances_")
    else:
        if len(x_test) > 3000:
            x_test = x_test.sample(3000, random_state=SEED)
            y_test = y_test.loc[x_test.index]
        result = permutation_importance(
            model,
            x_test,
            y_test,
            n_repeats=6,
            random_state=SEED,
            n_jobs=-1,
            scoring="neg_mean_absolute_error",
        )
        values = result.importances_mean

    total = float(np.sum(np.abs(values))) or 1.0
    pairs = sorted(
        ((name, float(abs(value) / total)) for name, value in zip(feature_cols, values)),
        key=lambda item: item[1],
        reverse=True,
    )
    return {name: round(value, 4) for name, value in pairs}


def train_champion(samples: int | None = None) -> dict:
    started = time.time()
    df = _load_or_generate_data(samples)
    feature_cols = [c for c in df.columns if c not in ("score", "status")]
    x = df[feature_cols]
    y = df["score"]
    x_train, x_test, y_train, y_test = train_test_split(
        x,
        y,
        test_size=TEST_SIZE,
        random_state=SEED,
    )

    leaderboard = []
    trained_models = {}
    for name, model in _candidate_models().items():
        print(f"\nTraining candidate: {name}")
        candidate_started = time.time()
        model.fit(x_train, y_train)
        metrics = _evaluate(model, x_test, y_test)
        elapsed = round(time.time() - candidate_started, 2)
        row = {
            "rank": 0,
            "model_type": name,
            "metrics": metrics,
            "train_seconds": elapsed,
        }
        leaderboard.append(row)
        trained_models[name] = model
        print(f"  MAE={metrics['mae']} RMSE={metrics['rmse']} R2={metrics['r2']} status_acc={metrics['status_accuracy']}")

    leaderboard.sort(key=lambda row: (row["metrics"]["mae"], row["metrics"]["rmse"], -row["metrics"]["r2"]))
    for idx, row in enumerate(leaderboard, start=1):
        row["rank"] = idx

    winner = leaderboard[0]
    winner_name = winner["model_type"]
    winner_model = trained_models[winner_name]
    importance = _feature_importance(winner_model, x_test, y_test, feature_cols)

    metadata = {
        "model_type": winner_name,
        "profile": "champion-tabular",
        "features": feature_cols,
        "trained_at": pd.Timestamp.now().isoformat(),
        "training_samples": len(x_train),
        "test_samples": len(x_test),
        "data_sources": ["Synthetic bootstrap data", "BMKG/GEE-ready feature schema"],
        "metrics": winner["metrics"],
        "feature_importance": importance,
        "status_thresholds": {"Rendah": "0-40", "Sedang": "41-70", "Tinggi": "71-100"},
        "champion_selection": {
            "criterion": "lowest MAE, then lowest RMSE, then highest R2",
            "leaderboard_file": "leaderboard.json",
        },
        "leaderboard": leaderboard,
        "notes": (
            "Champion model selected from local scikit-learn candidates. "
            "Metrics are internal synthetic/bootstrap evaluation until real sensor/GEE data is collected."
        ),
    }

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(winner_model, MODEL_DIR / "model.pkl")
    joblib.dump(metadata, MODEL_DIR / "metadata.pkl")
    with (MODEL_DIR / "metadata.json").open("w", encoding="utf-8") as output:
        json.dump(metadata, output, indent=2)
    with (MODEL_DIR / "leaderboard.json").open("w", encoding="utf-8") as output:
        json.dump(leaderboard, output, indent=2)

    elapsed = round(time.time() - started, 2)
    print(f"\nChampion: {winner_name}")
    print(f"Saved model artifacts to {MODEL_DIR}")
    print(f"Total train time: {elapsed}s")
    return metadata


def main():
    parser = argparse.ArgumentParser(description="Train champion PranaTaru scoring model")
    parser.add_argument("--samples", type=int, default=None, help="Generate N synthetic samples instead of reading data/synthetic_training.csv")
    args = parser.parse_args()
    train_champion(samples=args.samples)


if __name__ == "__main__":
    main()
