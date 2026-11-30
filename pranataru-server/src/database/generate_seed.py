"""
Generate seed SQL from BMKG + NDVI data.
Run: python3 src/database/generate_seed.py > src/database/seeds/001_sample_data.sql
"""

import json, csv
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).parent.parent.parent.parent / "pranataru-ai"
STATIONS = json.load(open(ROOT / "data" / "bmkg_stations.json"))["stations"]
NDVI = {s["kota"]: s["ndvi"] for s in json.load(open(ROOT / "data" / "station_ndvi.json"))}
PM25_FILE = ROOT / "data" / "bmkg_pm25_historical.csv"

# Read latest PM2.5 per city
latest_pm25 = {}
with open(PM25_FILE) as f:
    for row in csv.DictReader(f):
        latest_pm25[row["kota"]] = float(row["pm25"])

def sid(i, prefix="l"):
    return f"{prefix}{3000000 + i:07d}-0000-0000-0000-000000000000"

def did(i):
    return f"d{1000000 + i:07d}-0000-0000-0000-000000000000"

def rid(i):
    return f"r{4000000 + i:07d}-0000-0000-0000-000000000000"

# Area type classification
def get_area(kota, lat):
    coastal = ["Denpasar", "Manado", "Makassar", "Banda Aceh", "Kupang", "Ambon", "Ternate",
               "Batam", "Padang", "Cirebon", "Mataram", "Balikpapan"]
    urban   = ["Jakarta Pusat", "Bandung", "Surabaya", "Semarang", "Medan", "Palembang",
               "Pekanbaru", "Makassar", "Tangerang", "Bekasi", "Depok", "Bogor",
               "Malang", "Solo", "Lampung"]
    if kota in coastal: return "pantai"
    if kota in urban: return "urban"
    if "pantai" in kota.lower() or lat < -8: return "pantai"
    return "desa"

# Generate
now = datetime.now().strftime("%Y-%m-%dT12:00:00Z")
lines = ["-- Auto-generated seed from BMKG + GEE data", f"-- Generated: {now}\n"]

# Devices
lines.append("INSERT OR IGNORE INTO devices (id, name, api_key) VALUES")
devices = []
for i, s in enumerate(STATIONS):
    devices.append(f"  ('{did(i)}', 'Sensor {s['kota']}', 'pranataru-{s['kota'].lower().replace(' ','-')}')")
lines.append(",\n".join(devices) + ";\n")

# Locations
lines.append("INSERT OR IGNORE INTO locations (id, lat, lon, area_type, kota, provinsi) VALUES")
locs = []
for i, s in enumerate(STATIONS):
    area = get_area(s["kota"], s["lat"])
    locs.append(f"  ('{sid(i)}', {s['lat']}, {s['lon']}, '{area}', '{s['kota']}', '{s['provinsi']}')")
lines.append(",\n".join(locs) + ";\n")

# Readings (skip 1999750 here for brevity, just latest 3 per city)
ridx = 0
lines.append("-- Latest 3 readings per city")
lines.append("INSERT OR IGNORE INTO readings (id, device_id, location_id, pm25, lat, lon, recorded_at) VALUES")
rd = []
for i, s in enumerate(STATIONS):
    pm = latest_pm25.get(s["kota"], 30)
    for h in range(3):
        rd.append(f"  ('{rid(ridx)}', '{did(i)}', '{sid(i)}', {round(pm - h * 3 + 5, 1)}, {s['lat']}, {s['lon']}, '{now}')")
        ridx += 1
lines.append(",\n".join(rd) + ";\n")

# NDVI logs
lines.append("INSERT OR IGNORE INTO ndvi_logs (id, location_id, ndvi_value, fetched_at, source) VALUES")
nd = []
for i, s in enumerate(STATIONS):
    ndvi = NDVI.get(s["kota"], 0.3)
    nd.append(f"  ('n{4000000 + i:07d}-0000-0000-0000-000000000000', '{sid(i)}', {ndvi}, '{now}', 'sentinel-2')")
lines.append(",\n".join(nd) + ";\n")

# Scores (computed from formula as template)
lines.append("INSERT OR IGNORE INTO scores (id, location_id, pm25_avg, ndvi_value, green_priority_score, status, reasoning, computed_at) VALUES")
sc = []
for i, s in enumerate(STATIONS):
    pm = latest_pm25.get(s["kota"], 30)
    ndvi = NDVI.get(s["kota"], 0.3)
    pm25_norm = max(0, min(1, pm / 150))
    ndvi_norm = max(0, min(1, (ndvi + 1) / 2))
    score = round((0.6 * pm25_norm + 0.4 * (1 - ndvi_norm)) * 100, 1)
    status = "Rendah" if score <= 40 else "Sedang" if score <= 70 else "Tinggi"
    reason = f"PM2.5 rata-rata {pm:.1f} µg/m³. NDVI {ndvi:.2f}. Prioritas {'tinggi' if status == 'Tinggi' else 'sedang' if status == 'Sedang' else 'rendah'}."
    sc.append(f"  ('s{5000000 + i:07d}-0000-0000-0000-000000000000', '{sid(i)}', {pm:.1f}, {ndvi:.2f}, {score}, '{status}', '{reason}', '{now}')")
lines.append(",\n".join(sc) + ";\n")

sql = "\n".join(lines)
print(sql)

# Save
out = Path(__file__).parent / "seeds" / "001_sample_data.sql"
with open(out, "w") as f:
    f.write(sql)
print(f"\nSaved: {out}", file=__import__('sys').stderr)
