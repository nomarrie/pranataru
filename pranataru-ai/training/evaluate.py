"""
Evaluate trained model on random test points.
Shows example predictions vs expected.
"""

import joblib
import numpy as np
import pandas as pd
from pathlib import Path

MODEL_DIR = Path(__file__).parent.parent / "app" / "models"


def evaluate():
    model = joblib.load(MODEL_DIR / "model.pkl")
    metadata = joblib.load(MODEL_DIR / "metadata.pkl")

    print("=" * 60)
    print("Model Evaluation")
    print("=" * 60)
    print(f"Type: {metadata['model_type']}")
    print(f"Trained at: {metadata['trained_at']}")
    print(f"Samples: {metadata['training_samples']} train / {metadata['test_samples']} test")
    print(f"Features: {len(metadata['features'])}")
    print(f"\nMetrics:")
    for k, v in metadata['metrics'].items():
        print(f"  {k}: {v}")
    print(f"\nFeature Importance (top 5):")
    for i, (name, imp) in enumerate(list(metadata['feature_importance'].items())[:5]):
        print(f"  {i+1}. {name}: {imp}")

    # --- Example predictions ---
    print(f"\n{'─' * 60}")
    print("Sample Predictions (various scenarios)")
    print(f"{'─' * 60}")

    scenarios = [
        {"pm25_avg": 25, "ndvi_value": 0.6, "area": "desa",   "label": "Desa sehat"},
        {"pm25_avg": 95, "ndvi_value": 0.15, "area": "urban", "label": "Urban tercemar"},
        {"pm25_avg": 45, "ndvi_value": 0.3, "area": "urban",  "label": "Urban sedang"},
        {"pm25_avg": 30, "ndvi_value": 0.4, "area": "pantai", "label": "Pantai normal"},
        {"pm25_avg": 120, "ndvi_value": 0.1, "area": "urban", "label": "Urban kritis"},
        {"pm25_avg": 15, "ndvi_value": 0.7, "area": "hutan",  "label": "Hutan asri"},
        {"pm25_avg": 80, "ndvi_value": 0.2, "area": "pantai", "label": "Pantai tercemar"},
        {"pm25_avg": 55, "ndvi_value": 0.5, "area": "hotel",  "label": "Hotel cukup"},
    ]

    # Build feature vector for each scenario
    area_types = ["area_type_urban", "area_type_pantai", "area_type_desa",
                  "area_type_hotel", "area_type_hutan"]

    rows = []
    for s in scenarios:
        row = {
            "pm25_avg": s["pm25_avg"],
            "pm25_max": s["pm25_avg"] * 1.2,
            "pm25_min": s["pm25_avg"] * 0.8,
            "pm25_std": 10,
            "ndvi_value": s["ndvi_value"],
            "ndvi_trend": 0,
            "hour_of_day": 10,
            "day_of_week": 2,
            "reading_count_24h": 10,
        }
        for at in area_types:
            row[at] = 1 if at == f"area_type_{s['area']}" else 0
        rows.append(row)

    df = pd.DataFrame(rows)
    preds = model.predict(df[metadata['features']])

    for s, pred in zip(scenarios, preds):
        status = "Rendah" if pred <= 40 else "Sedang" if pred <= 70 else "Tinggi"
        print(f"  {s['label']:20s} → Score: {pred:.1f} ({status})")


if __name__ == "__main__":
    evaluate()
