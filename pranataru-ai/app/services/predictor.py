"""
Tabular scoring model wrapper: load, predict, feature importance.

The runtime artifact can be Random Forest, HistGradientBoosting, ExtraTrees, or
another sklearn-compatible regressor selected by training/train_champion.py.
"""

import joblib
import pandas as pd
from app.config import settings
from app.paths import resolve_project_path


class RFPredictor:
    def __init__(self):
        self.model = None
        self.metadata = None
        self._load()

    def _load(self):
        model_path = resolve_project_path(settings.model_path)
        if model_path.exists():
            self.model = joblib.load(model_path)
            meta_path = model_path.with_name("metadata.pkl")
            if meta_path.exists():
                self.metadata = joblib.load(meta_path)
            model_type = self.metadata.get("model_type", type(self.model).__name__) if self.metadata else type(self.model).__name__
            print(f"[Scorer] Model loaded: {model_path} ({model_type})")
        else:
            print(f"[Scorer] WARNING: Model not found at {model_path}")

    @property
    def is_loaded(self):
        return self.model is not None

    def predict(self, features: dict[str, float]) -> dict:
        if not self.is_loaded:
            return {"score": 50.0, "feature_importance": {}, "status": "Sedang"}

        feature_cols = self.metadata["features"] if self.metadata else list(features.keys())
        row = {col: features.get(col, 0.0) for col in feature_cols}
        df = pd.DataFrame([row])
        score = float(self.model.predict(df)[0])
        score = round(max(0, min(100, score)), 1)

        if score <= 40:
            status = "Rendah"
        elif score <= 70:
            status = "Sedang"
        else:
            status = "Tinggi"

        fi = {}
        if self.metadata:
            fi = self.metadata.get("feature_importance", {})

        return {"score": score, "status": status, "feature_importance": fi}

    def get_metrics(self) -> dict:
        if self.metadata:
            return {
                "model_type": self.metadata.get("model_type", ""),
                "profile": self.metadata.get("profile", ""),
                "features": self.metadata.get("features", []),
                "n_estimators": self.metadata.get("n_estimators", 0),
                "metrics": self.metadata.get("metrics", {}),
                "feature_importance": self.metadata.get("feature_importance", {}),
                "trained_at": self.metadata.get("trained_at", ""),
                "data_sources": self.metadata.get("data_sources", []),
                "champion_selection": self.metadata.get("champion_selection", {}),
                "leaderboard": self.metadata.get("leaderboard", []),
            }
        return {}


# Singleton
_predictor: RFPredictor | None = None


def get_predictor() -> RFPredictor:
    global _predictor
    if _predictor is None:
        _predictor = RFPredictor()
    return _predictor
