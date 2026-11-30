"""
Scoring Modifier — Two-Stage Hybrid

The tabular scorer produces a base score, then explicit modifiers adjust final score
to differentiate urban, forest, coastal, desert, and every point in between.

Modifiers applied:
  1. Area type multiplier (urban=1.35, hutan=0.55, etc.)
  2. Population density proxy (0-18 pts bonus near big cities)
  3. Elevation factor (highland = cleaner air, factor 0.72-1.0)
  4. Industrial zone penalty (+0-15 pts)
  5. Distance confidence (far from station = score uncertainty)
"""

import json
import math
import os
from typing import Optional

# ── Constants ──
AREA_MULTIPLIERS = {
    "kota": 1.35,
    "industrial": 1.40,
    "pantai": 0.85,
    "gurun": 1.15,
    "desa": 0.75,
    "hutan": 0.55,
    "lahan_kosong": 1.45,
    "tegalan": 1.20,
    "unknown": 1.00,
}

POP_BONUS = {
    "megacity": 18,
    "big": 12,
    "medium": 6,
    "small": 2,
    "rural": 0,
}

ELEVATION_BANDS = [
    (0, 500, 1.00),
    (500, 1000, 0.92),
    (1000, 2000, 0.82),
    (2000, 99999, 0.72),
]

DISTANCE_CONFIDENCE = [
    (5, 1.00),
    (20, 0.95),
    (50, 0.88),
    (100, 0.78),
    (99999, 0.60),
]

_HERE = os.path.dirname(__file__)
_DATA = os.path.join(_HERE, '..', '..', 'data')


# ── Load data ──
def _load_json(name):
    path = os.path.join(_DATA, name)
    if not os.path.exists(path):
        print(f"[Modifier] Warning: {name} not found")
        return {}
    with open(path) as f:
        return json.load(f)


_city_data = _load_json("city_population.json")
_industry_data = _load_json("industrial_zones.json")
_elevation_data = _load_json("elevation_grid.json")

_RES = _elevation_data.get("resolution", 0.5)
_ELEV_CELLS = _elevation_data.get("cells", {})
_CITIES = _city_data.get("cities", [])
_ZONES = _industry_data.get("zones", [])


# ── Helpers ──
def _haversine(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


# ── Modifier functions ──

def get_area_multiplier(area_type: str) -> float:
    return AREA_MULTIPLIERS.get(area_type, 1.0)


def get_population_proxy(lat: float, lon: float) -> int:
    """Distance-weighted population bonus from nearest cities."""
    distances = []
    for c in _CITIES:
        d = _haversine(lat, lon, c["lat"], c["lon"])
        if d < 5:
            return POP_BONUS.get(c["tier"], POP_BONUS.get("rural", 0))
        distances.append((d, c))
    distances.sort(key=lambda x: x[0])

    # Weighted by inverse distance (2 nearest cities)
    total_w = 0
    weighted = 0
    for d, c in distances[:3]:
        if d < 1:
            w = 1.0
        else:
            w = 1 / d
        bonus = POP_BONUS.get(c["tier"], 0)
        weighted += bonus * w
        total_w += w

    if total_w == 0:
        return 0
    return round(weighted / total_w)


def get_elevation_factor(lat: float, lon: float) -> float:
    """Lookup elevation from grid, return factor."""
    # Nearest cell
    cell_lat = round(lat / _RES) * _RES + _RES / 2 if lat >= 0 else round(lat / _RES) * _RES - _RES / 2
    cell_lon = round(lon / _RES) * _RES + _RES / 2 if lon >= 0 else round(lon / _RES) * _RES - _RES / 2
    key = f"{cell_lat:.1f},{cell_lon:.1f}"

    elev = _ELEV_CELLS.get(key, 50)

    for lo, hi, factor in ELEVATION_BANDS:
        if lo <= elev < hi:
            return factor
    return 1.0


def get_industry_penalty(lat: float, lon: float) -> int:
    """Check proximity to known industrial zones."""
    penalty = 0
    for z in _ZONES:
        d = _haversine(lat, lon, z["lat"], z["lon"])
        r = z.get("radius_km", 5)
        if d < r:
            # Closer = higher penalty
            factor = 1 - (d / r) ** 2  # quadratic falloff
            base = 15 if z.get("type") == "powerplant" else 12 if z.get("type") == "industrial" else 8
            penalty = max(penalty, round(base * factor))
        elif d < r * 3:
            factor = (r * 3 - d) / (r * 2)
            base = 8 if "industrial" in z.get("type", "") else 5
            penalty = max(penalty, round(base * max(0, factor)))
    return penalty


def get_distance_confidence(nearest_station_km: float) -> float:
    """Confidence decreases with distance to nearest station."""
    for max_km, factor in DISTANCE_CONFIDENCE:
        if nearest_station_km <= max_km:
            return factor
    return 0.60


def apply_modifiers(
    rf_score: float,
    pm25: float,
    ndvi: float,
    area_type: str,
    lat: float,
    lon: float,
    nearest_station_km: float = 50,
    return_breakdown: bool = True,
) -> dict:
    """
    Apply all modifiers to the tabular base score.

    Returns dict with final_score, status, and optional breakdown.
    """
    # 1. Area multiplier
    area_mult = get_area_multiplier(area_type)

    # 2. Population proxy
    pop_bonus = get_population_proxy(lat, lon)

    # 3. Elevation factor
    elev_factor = get_elevation_factor(lat, lon)

    # 4. Industry penalty
    industry_penalty = get_industry_penalty(lat, lon)

    # 5. NDVI degradation floor (very low NDVI = land is degraded)
    ndvi_floor = 0
    if ndvi < 0.12:
        ndvi_floor = round((0.12 - ndvi) * 150)  # NDVI 0.05 → +10, NDVI 0.01 → +16

    # 6. Compute intermediate
    base = rf_score
    after_area = base * area_mult
    after_elev = after_area * elev_factor
    after_pop = after_elev + pop_bonus
    after_industry = after_pop + industry_penalty
    after_ndvi_floor = after_industry + ndvi_floor

    # 7. Distance confidence
    confidence = get_distance_confidence(nearest_station_km)
    final_score = round(after_ndvi_floor * confidence, 1)

    # Enforce minimum score for degraded land
    if ndvi < 0.08 and final_score < 45:
        final_score = 45 + round((0.08 - ndvi) * 150)

    # Clamp 0-100
    final_score = max(0, min(100, final_score))

    # Status
    status = "Rendah" if final_score <= 40 else "Sedang" if final_score <= 70 else "Tinggi"

    result = {
        "final_score": final_score,
        "status": status,
    }

    if return_breakdown:
        result["breakdown"] = {
            "base_rf_score": round(base, 1),
            "area_multiplier": round(area_mult, 2),
            "after_area": round(after_area, 1),
            "elevation_factor": round(elev_factor, 2),
            "after_elevation": round(after_elev, 1),
            "population_bonus": pop_bonus,
            "after_population": round(after_pop, 1),
            "industry_penalty": industry_penalty,
            "after_industry": round(after_industry, 1),
            "ndvi_degradation_floor": ndvi_floor,
            "after_ndvi_floor": round(after_ndvi_floor, 1),
            "distance_confidence": round(confidence, 2),
            "closest_station_km": round(nearest_station_km, 1),
        }

    return result
