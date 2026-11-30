"""
Combine Real PM2.5 and GEE NDVI data for Green Priority Score model.

Pipeline:
1. Load real PM2.5 from Open-Meteo (bmkg_pm25_historical.csv)
2. Load real NDVI from GEE (station_ndvi.json)
3. Calculate features (avg, max, min, std)
4. Label using WHO/KLHK formula as baseline
5. Add non-linear adjustments
6. Output: CSV file for training
"""

import json
import numpy as np
import pandas as pd
from pathlib import Path

PM25_PATH = Path(__file__).parent.parent / "data" / "bmkg_pm25_historical.csv"
NDVI_PATH = Path(__file__).parent.parent / "data" / "station_ndvi.json"
OUTPUT_PATH = Path(__file__).parent.parent / "data" / "synthetic_training.csv"
N_SAMPLES = 100_000  # Will be augmented to reach this size for robust tree splitting

# Area type map mapping cities to likely area_type (we just use heuristics for training data)
AREA_MAP = {
    "Jakarta Pusat": "urban", "Bandung": "urban", "Surabaya": "urban",
    "Semarang": "urban", "Yogyakarta": "desa", "Denpasar": "pantai",
    "Medan": "urban", "Makassar": "urban", "Palembang": "urban",
    "Pontianak": "desa", "Banjarmasin": "desa", "Manado": "pantai",
    "Pekanbaru": "urban", "Banda Aceh": "pantai", "Mataram": "pantai",
    "Bogor": "desa", "Tangerang": "urban", "Bekasi": "urban",
    "Depok": "urban", "Malang": "desa", "Solo": "urban", "Cirebon": "pantai",
    "Batam": "pantai", "Padang": "pantai", "Lampung": "desa",
    "Balikpapan": "pantai", "Samarinda": "urban", "Palu": "pantai",
    "Kendari": "pantai", "Gorontalo": "pantai", "Ambon": "pantai",
    "Jayapura": "hutan", "Kupang": "pantai", "Ternate": "pantai",
}

def generate_training_data(n_samples=N_SAMPLES):
    if not PM25_PATH.exists() or not NDVI_PATH.exists():
        raise FileNotFoundError("Run data_pipeline.py first to fetch real PM2.5 and NDVI.")
        
    df_pm25 = pd.read_csv(PM25_PATH)
    
    with open(NDVI_PATH) as f:
        ndvi_data = json.load(f)
    ndvi_dict = {item["kota"]: item["ndvi"] for item in ndvi_data}
    
    # Calculate stats per city from the real 30 days
    city_stats = df_pm25.groupby("kota")["pm25"].agg(["mean", "max", "min", "std"]).reset_index()
    city_stats["std"] = city_stats["std"].fillna(5.0)
    
    np.random.seed(42)
    rows = []
    
    cities = city_stats["kota"].tolist()
    
    print(f"Augmenting {len(cities)} cities into {n_samples} training samples...")
    
    for i in range(n_samples):
        # Pick a random city to base the sample on
        city = np.random.choice(cities)
        stats = city_stats[city_stats["kota"] == city].iloc[0]
        
        # Base values from real data
        base_pm25 = stats["mean"]
        pm25_avg = max(5, np.random.normal(base_pm25, stats["std"]))
        pm25_max = pm25_avg + np.random.exponential(stats["max"] - base_pm25 if stats["max"] > base_pm25 else 10)
        pm25_min = max(0, pm25_avg - np.random.exponential(base_pm25 - stats["min"] if stats["min"] < base_pm25 else 5))
        
        ndvi_val = ndvi_dict.get(city, 0.3)
        ndvi_val = np.clip(np.random.normal(ndvi_val, 0.1), -0.2, 0.9)
        
        area_type = AREA_MAP.get(city, "urban")

        # Realistic LST: Urban and dry scrub are hotter, forest and water cooler
        base_lst = 33.0 if area_type == "urban" else (26.5 if area_type == "hutan" else 30.5)
        lst_val = np.clip(np.random.normal(base_lst, 3.5), 18.0, 45.0)

        # Water occurrence: pantai/swamp higher, urban/hutan lower
        base_water = 40.0 if area_type == "pantai" else (5.0 if area_type == "hutan" else 1.0)
        water_val = np.clip(np.random.exponential(base_water), 0.0, 100.0)

        # Karhutla & biomass fire vulnerability proxy
        fuel_dryness = max(0.0, min(1.0, (0.35 - ndvi_val) / 0.35)) if water_val < 10.0 else 0.0
        thermal_factor = max(0.0, min(1.0, (lst_val - 29.0) / 12.0))
        smoke_factor = max(0.0, min(1.0, (pm25_avg - 40.0) / 100.0))
        vuln_type = 1.2 if area_type in ("hutan", "desa") else 0.8
        karhutla_val = min(100.0, (0.4 * thermal_factor + 0.35 * fuel_dryness + 0.25 * smoke_factor) * 100.0 * vuln_type)
        
        rows.append({
            "pm25_avg": pm25_avg,
            "pm25_max": pm25_max,
            "pm25_min": pm25_min,
            "pm25_std": stats["std"] + np.random.normal(0, 2),
            "ndvi_value": ndvi_val,
            "ndvi_trend": np.random.normal(0, 0.05),
            "lst_celsius": lst_val,
            "water_occurrence": water_val,
            "karhutla_risk": karhutla_val,
            "hour_of_day": np.random.randint(0, 24),
            "day_of_week": np.random.randint(0, 7),
            "reading_count_24h": np.random.randint(10, 24),
            "area_type": area_type
        })
        
    df = pd.DataFrame(rows)
    
    # --- TARGET: BASE FORMULA (WHO/KLHK + MULTIMODAL SATELLITE) ---
    pm25_norm = np.clip((df["pm25_avg"] - 0) / (150 - 0), 0, 1)
    ndvi_norm = np.clip((df["ndvi_value"] - (-1)) / (1 - (-1)), 0, 1)
    lst_norm = np.clip((df["lst_celsius"] - 20) / (45 - 20), 0, 1)

    base_score = (0.50 * pm25_norm + 0.30 * (1 - ndvi_norm) + 0.20 * lst_norm) * 100

    # --- NON-LINEAR ADJUSTMENTS ---
    urban_penalty = (df["area_type"] == "urban") * 5 * pm25_norm
    hutan_bonus = (df["area_type"] == "hutan") * -8 * (1 - ndvi_norm)
    pantai_relief = (df["area_type"] == "pantai") * -3 * pm25_norm
    high_pm_amp = (df["pm25_avg"] > 100) * 5 * (df["pm25_avg"] - 100) / 100
    morning_peak = ((df["hour_of_day"] >= 7) & (df["hour_of_day"] <= 9)) * 2
    karhutla_urgency = (df["karhutla_risk"] > 55.0) * 6.0 * ((df["karhutla_risk"] - 55.0) / 45.0)

    score = (
        base_score
        + urban_penalty
        + hutan_bonus
        + pantai_relief
        + high_pm_amp
        + morning_peak
        + karhutla_urgency
        + np.random.normal(0, 2.5, n_samples)
    )

    df["score"] = np.clip(score, 0, 100).round(1)

    # --- DERIVED STATUS ---
    def to_status(s):
        if s <= 40: return "Rendah"
        elif s <= 70: return "Sedang"
        return "Tinggi"

    df["status"] = df["score"].apply(to_status)

    # --- ONE-HOT AREA TYPE ---
    # Ensure all columns exist even if some area types weren't sampled
    for at in ["urban", "pantai", "desa", "hotel", "hutan"]:
        df[f"area_type_{at}"] = (df["area_type"] == at).astype(int)
        
    df.drop("area_type", axis=1, inplace=True)

    return df

if __name__ == "__main__":
    print(f"Generating augmented training data from REAL dataset...")
    df = generate_training_data(N_SAMPLES)
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUTPUT_PATH, index=False)
    print(f"Saved to {OUTPUT_PATH}")
    print(f"Shape: {df.shape}")
    print(f"Score distribution:")
    print(f"  Min: {df['score'].min():.1f}, Max: {df['score'].max():.1f}")
    print(f"  Mean: {df['score'].mean():.1f}, Std: {df['score'].std():.1f}")
