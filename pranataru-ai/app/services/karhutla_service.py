"""
karhutla_service.py — AI & Heuristic Karhutla (Wildfire & Peatland) Risk Engine
================================================================================
Implements an Indonesian-context Fire Danger & Smoke Risk Index (FDRS Proxy).
Combines thermal satellite stress (LST), vegetation moisture/dryness (NDVI),
surface water occurrence (GSW), biomass smoke haze (PM2.5), and land cover.
"""

from __future__ import annotations
from typing import Dict, Any


def calculate_karhutla_risk(
    pm25: float,
    lst: float,
    ndvi: float,
    water_occ: float = 0.0,
    area_type: str = "unknown",
    slope: float = 0.0,
) -> Dict[str, Any]:
    """
    Calculate comprehensive Karhutla & biomass smoke risk score (0 - 100).

    Parameters:
    - pm25: Particulate Matter 2.5 concentration in µg/m³
    - lst: Land Surface Temperature in °C
    - ndvi: Normalized Difference Vegetation Index (-1 to +1)
    - water_occ: Surface water occurrence percentage (0 - 100%)
    - area_type: Land classification (hutan, lahan_kosong, desa, kota, dll)
    - slope: Terrain slope in degrees (steeper slopes accelerate uphill fire spread)
    """
    # 1. Thermal Stress (LST)
    # Tropical forest normal: 24-28°C. Dry degraded peatland: 34-45°C.
    if lst <= 25.0:
        thermal_score = 5.0
    elif lst <= 30.0:
        thermal_score = 15.0 + (lst - 25.0) * 4.0  # 15 - 35
    elif lst <= 36.0:
        thermal_score = 35.0 + (lst - 30.0) * 6.5  # 35 - 74
    else:
        thermal_score = min(100.0, 74.0 + (lst - 36.0) * 4.5)

    # 2. Fuel Dryness (NDVI & Water Occurrence)
    # Lower NDVI in dry seasons indicates desiccated scrub / dried peat litter
    if ndvi <= 0.15:
        dryness_score = 90.0
    elif ndvi <= 0.30:
        dryness_score = 65.0 - (ndvi - 0.15) * 100.0  # 65 - 50
    elif ndvi <= 0.50:
        dryness_score = 50.0 - (ndvi - 0.30) * 125.0  # 50 - 25
    else:
        dryness_score = max(5.0, 25.0 - (ndvi - 0.50) * 50.0)

    # Water presence directly mitigates wildfire ignition
    if water_occ >= 30.0:
        dryness_score *= 0.25
    elif water_occ >= 10.0:
        dryness_score *= 0.55
    elif water_occ > 0.0:
        dryness_score *= 0.85

    # 3. Smoke & Haze Indicator (PM2.5)
    # Smoldering peat fires produce colossal PM2.5 emissions (>100 to >300 µg/m³)
    if pm25 <= 15.0:
        smoke_score = 5.0
    elif pm25 <= 55.0:
        smoke_score = 15.0 + (pm25 - 15.0) * 0.875  # 15 - 50
    elif pm25 <= 100.0:
        smoke_score = 50.0 + (pm25 - 55.0) * 0.667  # 50 - 80
    else:
        smoke_score = min(100.0, 80.0 + (pm25 - 100.0) * 0.20)

    # 4. Slope Factor (fire spreads faster upslope via radiant pre-heating)
    slope_factor = min(20.0, slope * 0.6)

    # 5. Land Vulnerability Multiplier
    area_lower = (area_type or "").lower()
    if any(k in area_lower for k in ["hutan", "forest", "lahan_kosong", "gambut", "peat"]):
        vuln_mult = 1.25
        fuel_type = "Biomassa Hutan / Gambut Kering (Rentan Terbakar)"
    elif any(k in area_lower for k in ["desa", "tegalan", "pertanian"]):
        vuln_mult = 1.05
        fuel_type = "Semak Belukar / Area Perkebunan"
    elif any(k in area_lower for k in ["pantai"]):
        vuln_mult = 0.85
        fuel_type = "Pesisir / Lahan Terbuka Basah"
    else:
        vuln_mult = 0.80  # Kota / Urban concrete suppresses wildfire spread
        fuel_type = "Lahan Terbangun / Perkotaan"

    # Composite Raw Score
    composite_raw = (
        0.35 * thermal_score
        + 0.35 * dryness_score
        + 0.20 * smoke_score
        + 0.10 * slope_factor
    ) * vuln_mult

    final_score = round(max(0.0, min(100.0, composite_raw)), 1)

    # Risk Classification
    if final_score <= 30.0:
        level = "Rendah (Aman)"
        badge_color = "emerald"
        action = "Kondisi vegetasi lembap dan risiko penyalaan api minim. Lakukan patroli pemantauan rutin."
    elif final_score <= 55.0:
        level = "Sedang (Waspada)"
        badge_color = "amber"
        action = "Suhu meningkat dan vegetasi mulai mengering. Sosialisasi larangan membuka lahan dengan membakar (zero burning)."
    elif final_score <= 75.0:
        level = "Tinggi (Siaga)"
        badge_color = "orange"
        action = "Peringatan Siaga Karhutla! Siagakan sekat bakar hijau, patroli darat Manggala Agni, dan cek ketersediaan embung/sekat kanal."
    else:
        level = "Ekstrem (Awas / Bahaya Karhutla)"
        badge_color = "red"
        action = "DARURAT KARHUTLA: Potensi kebakaran aktif atau paparan kabut asap pekat! Segera aktivasi pembasahan gambut (rewetting), sekat perimeter api, dan wajibkan masker respirator N95."

    is_smoke_haze = pm25 >= 75.0 and (lst >= 31.0 or ndvi <= 0.30)

    return {
        "score": final_score,
        "level": level,
        "badge_color": badge_color,
        "is_smoke_haze_detected": is_smoke_haze,
        "fuel_type": fuel_type,
        "action": action,
        "factors": {
            "thermal_score": round(thermal_score, 1),
            "dryness_score": round(dryness_score, 1),
            "smoke_score": round(smoke_score, 1),
            "slope_factor": round(slope_factor, 1),
            "vulnerability_multiplier": vuln_mult,
        },
    }

