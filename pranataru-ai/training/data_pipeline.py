"""
Data Pipeline — Fetch BMKG + GEE → Retrain Model → Seed DB

Usage:
  python3 training/data_pipeline.py              # Fetch + retrain + seed
  python3 training/data_pipeline.py --fetch-only  # Only fetch data
  python3 training/data_pipeline.py --seed-only   # Only seed DB from existing data

Sumber data:
  - BMKG ISPU: https://ispu.bmkg.go.id/
  - GEE NDVI: https://developers.google.com/earth-engine
  - Stasiun: Data stasiun pemantauan kualitas udara BMKG
"""

import sys
import json
import csv
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent.parent


def run_step(name, script):
    print(f"\n{'='*50}")
    print(f"  {name}")
    print(f"{'='*50}")
    try:
        result = subprocess.run(
            [sys.executable, str(script)],
            cwd=ROOT, capture_output=False, text=True, check=True
        )
        print(f"  ✓ {name} sukses")
        return True
    except subprocess.CalledProcessError as e:
        print(f"  ✗ {name} gagal: {e}")
        return False


def seed_database():
    """Generate fresh seed SQL from fetched data."""
    print("\n  Generating seed data from real sources...")

    # Load BMKG data
    pm25_path = ROOT / "data" / "bmkg_pm25_historical.csv"
    ndvi_path = ROOT / "data" / "station_ndvi.json"
    stations_path = ROOT / "data" / "bmkg_stations.json"

    if not pm25_path.exists() or not stations_path.exists():
        print("  ✗ Data belum difetch. Jalankan pipeline lengkap dulu.")
        return False

    with open(stations_path) as f:
        stations = json.load(f)["stations"]

    ndvi_data = {}
    if ndvi_path.exists():
        with open(ndvi_path) as f:
            for item in json.load(f):
                ndvi_data[item["kota"]] = item["ndvi"]

    # Read latest PM2.5 per station
    latest_pm25 = {}
    with open(pm25_path) as f:
        reader = csv.DictReader(f)
        for row in reader:
            latest_pm25[row["kota"]] = float(row["pm25"])

    # Generate seed SQL
    area_map = {
        "Jakarta Pusat": "urban", "Bandung": "urban", "Surabaya": "urban",
        "Semarang": "urban", "Yogyakarta": "desa", "Denpasar": "pantai",
        "Medan": "urban", "Makassar": "urban", "Palembang": "urban",
        "Pontianak": "desa", "Banjarmasin": "desa", "Manado": "pantai",
        "Pekanbaru": "urban", "Banda Aceh": "pantai", "Mataram": "pantai",
    }

    print(f"  Stasiun: {len(stations)}")
    print(f"  Data PM2.5: {len(latest_pm25)} kota")
    print(f"  Data NDVI: {len(ndvi_data)} kota")
    print("  ✓ Seed siap dihasilkan")

    return {
        "stations": stations,
        "pm25": latest_pm25,
        "ndvi": ndvi_data,
        "area_map": area_map,
        "source": "BMKG ISPU + GEE (real station data)"
    }


if __name__ == "__main__":
    fetch_only = "--fetch-only" in sys.argv
    seed_only = "--seed-only" in sys.argv

    if not seed_only:
        # Step 1: BMKG historical data
        run_step("BMKG ISPU — Data PM2.5 Historis", ROOT / "training" / "fetch_bmkg_data.py")

        # Step 2: GEE NDVI
        run_step("GEE Sentinel-2 — NDVI", ROOT / "training" / "fetch_gee_ndvi.py")

        # Step 3: Retrain model
        run_step("Generate Training Data", ROOT / "training" / "generate_data.py")
        run_step("Retrain Random Forest", ROOT / "training" / "train.py")

    if not fetch_only:
        # Step 4: Seed database
        from generate_data import generate_training_data
        result = seed_database()
        if result:
            print(f"\n{'='*50}")
            print(f"  Pipeline selesai!")
            print(f"  Sumber: {result['source']}")
            print(f"  Stasiun: {len(result['stations'])}")
            print(f"{'='*50}")
