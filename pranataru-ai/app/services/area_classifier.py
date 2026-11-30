"""
Area type classifier from coordinates.

3-tier approach:
  1. Known industrial zones
  2. Known urban centers (from city population data)
  3. Resort/hotel areas
  4. Coastal check
  5. Forest regions
  6. Default to rural (desa)
"""

import json
import math
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent.parent / "data"


def _haversine_km(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


# Load city/industry data + elevation grid
def _load_data():
    _cities, _zones, _elev = [], [], {}
    try:
        with open(DATA_DIR / "city_population.json") as f:
            _cities = json.load(f).get("cities", [])
    except: pass
    try:
        with open(DATA_DIR / "industrial_zones.json") as f:
            _zones = json.load(f).get("zones", [])
    except: pass
    try:
        with open(DATA_DIR / "elevation_grid.json") as f:
            ed = json.load(f)
            _elev = ed.get("cells", {})
            _elev_res = ed.get("resolution", 0.5)
    except: pass
    return _cities, _zones, _elev, _elev_res

_CITIES, _ZONES, _ELEV_CELLS, _ELEV_RES = _load_data()

# Urban radii per tier (km)
_RADII = {"megacity": 15, "big": 10, "medium": 6, "small": 4}



# Forest region bounding boxes
_FOREST = [
    {"name": "Kalimantan Tengah", "lat_min": -3.5, "lat_max": 2.5, "lon_min": 109, "lon_max": 118},
    {"name": "Papua Tengah",      "lat_min": -5.0, "lat_max": 0.0, "lon_min": 134, "lon_max": 141},
    {"name": "Sulawesi Tengah",   "lat_min": -3.0, "lat_max": 0.0, "lon_min": 119, "lon_max": 123},
    {"name": "Sumatra tengah",    "lat_min": -3.0, "lat_max": 2.0, "lon_min": 100, "lon_max": 103},
    # Bali mountain forests
    {"name": "Bali Bedugul",      "lat_min": -8.35, "lat_max": -8.15, "lon_min": 115.05, "lon_max": 115.25},
    {"name": "Bali Kintamani",    "lat_min": -8.35, "lat_max": -8.15, "lon_min": 115.30, "lon_max": 115.50},
    {"name": "Bali Batukaru",     "lat_min": -8.45, "lat_max": -8.30, "lon_min": 115.05, "lon_max": 115.20},
    {"name": "Bali Timur",        "lat_min": -8.50, "lat_max": -8.30, "lon_min": 115.55, "lon_max": 115.70},
    {"name": "Bali Barat",        "lat_min": -8.25, "lat_max": -8.10, "lon_min": 114.50, "lon_max": 114.70},
    # Java mountain forests
    {"name": "Jawa Barat",        "lat_min": -7.0, "lat_max": -6.5, "lon_min": 106.5, "lon_max": 108.0},
    {"name": "Jawa Tengah",        "lat_min": -7.5, "lat_max": -7.0, "lon_min": 109.5, "lon_max": 111.0},
    {"name": "Jawa Timur",         "lat_min": -8.2, "lat_max": -7.5, "lon_min": 112.5, "lon_max": 114.0},
]

# Lahan kritis / deforested / degraded land zones
# These are known deforested or critically degraded areas
_LAHAN_KRITIS = [
    {"name": "Riau deforestasi",       "lat_min": 0.0, "lat_max": 1.5, "lon_min": 100.5, "lon_max": 103.0},
    {"name": "Kaltim pit mining",      "lat_min": -0.5, "lat_max": 1.5, "lon_min": 115.5, "lon_max": 117.5},
    {"name": "Kalsel pit mining",      "lat_min": -3.8, "lat_max": -2.5, "lon_min": 114.5, "lon_max": 116.0},
    {"name": "S. Sumatra deforestasi",  "lat_min": -4.5, "lat_max": -3.0, "lon_min": 103.5, "lon_max": 105.0},
    {"name": "Jawa utara tegalan",     "lat_min": -7.0, "lat_max": -6.5, "lon_min": 108.0, "lon_max": 114.0},
    {"name": "NTB kering",             "lat_min": -8.9, "lat_max": -8.3, "lon_min": 116.0, "lon_max": 119.0},
    {"name": "NTT kering",             "lat_min": -10.5, "lat_max": -8.2, "lon_min": 119.0, "lon_max": 125.0},
    {"name": "Papau selatan savana",   "lat_min": -8.6, "lat_max": -7.0, "lon_min": 138.0, "lon_max": 141.0},
]

# Coastal proximity threshold (km)
COASTAL_KM = 3.0


def _is_coastal(lat, lon):
    """Simplified: check if near any coastline."""
    coastal_zones = [
        (-8.9, -8.5, 114.5, 115.6),    # Bali south
        (1.3, 1.8, 124.5, 125.2),       # North Sulawesi
        (-8.3, -7.5, 105.0, 114.5),     # South Java
        (-6.5, -5.8, 106.5, 112.8),     # North Java
        (-6.0, 5.5, 95.0, 101.0),       # Sumatra west
        (-4.0, 2.0, 116.0, 119.0),      # Kalimantan east
        (-4.0, 0.0, 126.0, 131.0),      # Maluku
        (-3.0, 0.0, 134.0, 141.0),      # Papua north
        (-11.0, -8.0, 115.0, 125.0),    # Nusa Tenggara
    ]
    for lat_min, lat_max, lon_min, lon_max in coastal_zones:
        if lat_min <= lat <= lat_max and lon_min <= lon <= lon_max:
            # Check edge proximity (within 0.03° ≈ 3.3km)
            lat_to_edge = min(abs(lat - lat_min), abs(lat - lat_max))
            lon_to_edge = min(abs(lon - lon_min), abs(lon - lon_max))
            if lat_to_edge < 0.03 or lon_to_edge < 0.03:
                return True
    return False


def _get_elevation(lat, lon):
    """Lookup approximate elevation from grid."""
    res = _ELEV_RES
    cell_lat = round(lat / res) * res + res / 2 if lat >= 0 else round(lat / res) * res - res / 2
    cell_lon = round(lon / res) * res + res / 2 if lon >= 0 else round(lon / res) * res - res / 2
    key = f"{cell_lat:.1f},{cell_lon:.1f}"
    return _ELEV_CELLS.get(key, 50)


ELEVATION_FOREST_MIN = 600


def classify_area_type(lat, lon):
    """
    Determine area_type from coordinates.

    Returns: "industrial", "kota", "pantai", "hutan", "desa", "lahan_kosong"
    """
    # 1. Check industrial zones first (highest priority)
    for z in _ZONES:
        d = _haversine_km(lat, lon, z["lat"], z["lon"])
        if d < z.get("radius_km", 5):
            return "industrial"
        # Within 2x radius = urban with industry influence
        if d < z.get("radius_km", 5) * 2:
            break  # proximity but not inside



    # 3. Urban centers from city population data
    for c in _CITIES:
        radius = _RADII.get(c.get("tier", "small"), 5)
        d = _haversine_km(lat, lon, c["lat"], c["lon"])
        if d < radius:
            return "kota"
        # Check extended radius for tier+big/megacity
        if d < radius * 1.5 and c.get("tier") in ("megacity", "big"):
            return "kota"

    # 4. Lahan kritis / degraded land
    for region in _LAHAN_KRITIS:
        if region["lat_min"] <= lat <= region["lat_max"] and region["lon_min"] <= lon <= region["lon_max"]:
            return "lahan_kosong"

    # 5. Coastal check
    if _is_coastal(lat, lon):
        return "pantai"

    # 6. Forest regions (bounding box + elevation check)
    elev = _get_elevation(lat, lon)
    for region in _FOREST:
        if region["lat_min"] <= lat <= region["lat_max"] and region["lon_min"] <= lon <= region["lon_max"]:
            return "hutan"

    # 6b. Elevation-based forest detection: high elevation + not urban/coastal/lahan_kritis
    if elev > ELEVATION_FOREST_MIN:
        return "hutan"

    # 7. Default: check distance to nearest city
    min_city_km = float("inf")
    for c in _CITIES:
        d = _haversine_km(lat, lon, c["lat"], c["lon"])
        if d < min_city_km:
            min_city_km = d
    if min_city_km > 20:
        return "lahan_kosong"  # remote from any city → likely undeveloped

    return "desa"
