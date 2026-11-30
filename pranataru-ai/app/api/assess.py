"""
Dynamic location assessment endpoint.

GET /api/v1/assess?lat=X&lon=Y

Two-stage hybrid scoring:
  1. Tabular scorer → base score (PM2.5/NDVI driven)
  2. Scoring modifier → adjusts for area type, population, elevation, industry, confidence
"""

from fastapi import APIRouter, Query, HTTPException, Body
import asyncio
from datetime import datetime, timezone
from app.services.area_classifier import classify_area_type
from app.services.predictor import get_predictor
from app.services.scoring_modifier import apply_modifiers
from app.services.karhutla_service import calculate_karhutla_risk
from app.services.orchestrator import _get_plant_candidates, _generate_template_reasoning
from app.schemas.models import (
    PredictResponseData, Recommendation, Co2Estimation,
)

router = APIRouter()

# Indonesia bounding box
INDONESIA = {"lat_min": -11.0, "lat_max": 6.0, "lon_min": 95.0, "lon_max": 141.0}


# NDVI estimation per area type (when station interpolation is too optimistic)
# These are the EXPECTED NDVI ranges for each land type
_AREA_NDVI = {
    "hutan": (0.6, 0.85, 0.0),      # forest → HIGH ndvi
    "pantai": (0.1, 0.35, 0.0),      # coastal → LOW-MEDIUM ndvi
    "desa": (0.25, 0.5, 0.0),        # rural village → MEDIUM ndvi
    "kota": (0.08, 0.25, -0.15),    # city center → LOW ndvi (penalty)
    "industrial": (0.05, 0.2, -0.2), # industrial → VERY LOW ndvi
    "lahan_kosong": (0.05, 0.19, -0.10),  # barren → LOW ndvi (~0.08-0.12)
    "tegalan": (0.08, 0.25, -0.05),   # dry field → moderate-low ndvi (~0.12-0.18)
    "gurun": (0.01, 0.08, -0.35),    # desert → EXTREME LOW
    "unknown": (0.2, 0.4, -0.05),
}


def _adjust_ndvi(ndvi_raw: float, area_type: str) -> float:
    """
    Adjust interpolated NDVI to be realistic for the area type.

    Station-interpolated NDVI is always ~0.3-0.5 because stations are in cities.
    For barren/lahan_kosong, the real NDVI should be much lower.
    """
    if area_type not in _AREA_NDVI:
        return ndvi_raw

    expected_min, expected_max, penalty = _AREA_NDVI[area_type]
    # Blend: 70% area-expected + 30% interpolated (conservative)
    adjusted = 0.7 * ((expected_min + expected_max) / 2) + 0.3 * ndvi_raw
    # Apply additional penalty for barren types
    adjusted += penalty
    return max(0.01, min(0.95, round(adjusted, 3)))


def _build_features(
    pm25_val: float,
    ndvi_val: float,
    area_type: str,
    lst_val: float = 30.0,
    water_val: float = 0.0,
    karhutla_val: float = 0.0,
) -> dict:
    """Build feature vector for the tabular scorer."""
    area_types = ["urban", "pantai", "desa", "hotel", "hutan"]
    features = {
        "pm25_avg": round(pm25_val, 1),
        "pm25_max": round(pm25_val * 1.3, 1),
        "pm25_min": round(pm25_val * 0.7, 1),
        "pm25_std": 15.0,
        "ndvi_value": round(ndvi_val, 2),
        "ndvi_trend": 0.0,
        "lst_celsius": round(lst_val, 1),
        "water_occurrence": round(water_val, 1),
        "karhutla_risk": round(karhutla_val, 1),
        "hour_of_day": datetime.now(timezone.utc).hour,
        "day_of_week": datetime.now(timezone.utc).weekday(),
        "reading_count_24h": 8,
    }
    # Map non-standard types to closest scorer type
    rf_type = area_type
    if area_type in ("kota", "industrial", "lahan_kosong", "tegalan", "gurun"):
        rf_type = "urban"
    for at in area_types:
        features[f"area_type_{at}"] = 1.0 if at == rf_type else 0.0
    return features


@router.get("/assess")
async def assess_location(
    lat: float = Query(...),
    lon: float = Query(...),
    n_neighbors: int = Query(4, ge=2, le=10),
    year: int = Query(None, description="Tahun historis opsional"),
):
    # Validate Indonesia bounds
    if not (INDONESIA["lat_min"] <= lat <= INDONESIA["lat_max"] and
            INDONESIA["lon_min"] <= lon <= INDONESIA["lon_max"]):
        raise HTTPException(status_code=400, detail="Koordinat di luar wilayah Indonesia")

    from app.services.gee_service import get_realtime_ndvi, get_realtime_landcover, get_realtime_lst, get_realtime_no2, get_realtime_slope, get_realtime_water

    # 1. Fetch satellite data in parallel
    area_type_task = get_realtime_landcover(lat, lon, year=year)
    ndvi_task = get_realtime_ndvi(lat, lon, year=year)
    lst_task = get_realtime_lst(lat, lon, year=year)
    no2_task = get_realtime_no2(lat, lon, year=year)
    slope_task = get_realtime_slope(lat, lon)
    water_task = get_realtime_water(lat, lon)

    area_type, ndvi_raw, lst_val, no2_val, slope_data, water_val = await asyncio.gather(
        area_type_task, ndvi_task, lst_task, no2_task, slope_task, water_task
    )

    if ndvi_raw is None: ndvi_raw = 0.3
    if lst_val is None or lst_val <= 0: lst_val = 30.0
    if no2_val is None or no2_val <= 0: no2_val = 40.0

    # User request: use satellite NO2 as proxy for PM2.5 pollution metric
    pm25_val = no2_val

    # 2. Classify area type local fallback
    if area_type == "unknown" or not area_type:
        area_type = classify_area_type(lat, lon)

    # 2b. Adjust NDVI to be area-aware (barren land ≠ city NDVI)
    ndvi_val = _adjust_ndvi(ndvi_raw, area_type)

    # 2c. Compute Karhutla & biomass smoke risk score
    karhutla_data = calculate_karhutla_risk(
        pm25=pm25_val,
        lst=lst_val,
        ndvi=ndvi_val,
        water_occ=water_val,
        area_type=area_type,
        slope=slope_data.get("slope", 0.0),
    )

    # 3. Build features → scorer predict
    features = _build_features(
        pm25_val=pm25_val,
        ndvi_val=ndvi_val,
        area_type=area_type,
        lst_val=lst_val,
        water_val=water_val,
        karhutla_val=karhutla_data.get("score", 0.0),
    )
    rf = get_predictor()
    rf_result = rf.predict(features)

    # 4. Apply scoring modifiers
    modifier_result = apply_modifiers(
        rf_score=rf_result["score"],
        pm25=pm25_val,
        ndvi=ndvi_val,
        area_type=area_type,
        lat=lat,
        lon=lon,
        nearest_station_km=0, # not using stations anymore
        return_breakdown=True,
    )

    final_score = modifier_result["final_score"]
    final_status = modifier_result["status"]
    modifier_breakdown = modifier_result["breakdown"]

    # 5. Get plant recommendations (based on final score/status)
    # Tanaman dikosongkan karena sekarang akan di-fetch secara asynchronous via LLM dari jurnal
    plants = []
    total_co2 = 0


    return {
        "success": True,
        "data": {
            "location": {
                "lat": lat,
                "lon": lon,
                "area_type": area_type,
                "nearest_stations": [],
            },
            "pm25": {"value": pm25_val, "method": "gee_no2_proxy", "stations_used": 0},
            "no2": {"value": no2_val, "method": "gee_satellite"},
            "lst": {"value": lst_val, "method": "gee_satellite"},
            "slope": {"elevation": slope_data["elevation"], "slope": slope_data["slope"], "method": "gee_srtm"},
            "water": {"occurrence": water_val, "method": "gee_jrc_water"},
            "ndvi": {"value": ndvi_raw, "method": "gee_satellite", "stations_used": 0},
            "ndvi_adjusted": ndvi_val,
            "ndvi_raw": ndvi_raw,
            "ndvi_adjustment_note": f"Adjusted from {ndvi_raw:.2f} to {ndvi_val:.2f} for {area_type}",
            "green_priority_score": final_score,
            "karhutla_risk": karhutla_data,
            "status": final_status,
            "base_rf_score": round(rf_result["score"], 1),
            "reasoning": "",
            "modifier_breakdown": modifier_breakdown,
            "feature_importance": rf_result["feature_importance"],
            "recommendations": [Recommendation(**p) for p in plants],
            "co2_estimation": Co2Estimation(total_per_year=round(total_co2, 1), methodology="Estimasi berdasarkan jenis tanaman dengan survival rate 80%."),
            "saran_aksi": "",
            "model_version": "tabular-v1.0 (two-stage hybrid)",
            "score_source": "scorer+hybrid-assess",
            "vision_source": None,
            "computed_at": datetime.now(timezone.utc).isoformat(),
        },
    }

from pydantic import BaseModel
class LlmRequest(BaseModel):
    pm25: float
    pm25_source: str = "satellite_or_model"
    pm25_satellite_proxy: float | None = None
    ndvi: float
    lst: float
    no2: float
    slope: float
    elevation: float
    water: float
    area: str
    status: str
    hw_pm1_0: float | None = None
    hw_pm2_5: float | None = None
    hw_pm10: float | None = None
    karhutla_risk: dict | None = None

from fastapi.responses import StreamingResponse

@router.post("/analyze_llm")
async def analyze_llm(req: LlmRequest):
    from app.config import settings
    import httpx, json

    prompt = f"""Kamu adalah pakar lingkungan AI. Berikut data lingkungan area ini:
- PM2.5 utama ({req.pm25_source}): {req.pm25:.1f} µg/m3
- NO2 satelit: {req.no2:.1f}
- Suhu Permukaan (LST): {req.lst:.1f}°C
- Indeks Kehijauan (NDVI): {req.ndvi:.2f}
- Tipe Area: {req.area}
- Status Prioritas Penghijauan: {req.status}"""

    if req.pm25_satellite_proxy is not None and req.pm25_source == "hardware_pms_realtime":
        prompt += f"\n- Pembanding proxy PM2.5 dari satelit/model: {req.pm25_satellite_proxy:.1f} µg/m3"

    if req.hw_pm2_5 is not None:
        prompt += f"""\n\nTAMBAHAN DATA SENSOR FISIK LOKAL (Sangat Akurat & Real-Time):
- Polusi PM1.0: {req.hw_pm1_0} µg/m3
- Polusi PM2.5: {req.hw_pm2_5} µg/m3
- Polusi PM10: {req.hw_pm10} µg/m3\n\nKarena ada data sensor fisik lokal, kamu WAJIB menjadikan data PM2.5 lokal ini sebagai patokan utama tingkat polusi (bukan NO2 satelit) dalam analisismu!"""

    is_karhutla_risk = (
        (req.pm25 >= 80.0 and req.lst >= 31.0 and req.ndvi <= 0.30)
        or (req.karhutla_risk and req.karhutla_risk.get("score", 0) >= 55.0)
    )

    if is_karhutla_risk:
        action_note = req.karhutla_risk.get("action", "") if req.karhutla_risk else ""
        risk_lvl = req.karhutla_risk.get("level", "Tinggi / Siaga") if req.karhutla_risk else "Tinggi"
        prompt += (
            f"\n\nPERINGATAN ANOMALI & RISIKO KARHUTLA ({risk_lvl}): Area ini terdeteksi memiliki kerawanan kebakaran hutan/lahan dan paparan kabut asap biomassa. "
            f"Tindakan prioritas: {action_note}. "
            "Kamu WAJIB menyinggung potensi paparan kabut asap Karhutla, kepatuhan masker respirator N95, serta aksi sekat bakar hijau (green firebreak) dan pembasahan/restorasi gambut."
        )

    prompt += """\n\nBerikan analisis singkat, padat, dan jelas (Maksimal 1 paragraf pendek) mengenai kondisi area ini. Sebutkan angka data secara singkat agar terlihat analitis.
Setelah paragraf tersebut, Wajib buatlah sebuah list (bullet points) singkat berisi solusi atau tindakan penghijauan yang spesifik."""

    def _build_deterministic_fallback() -> str:
        pm_val = req.hw_pm2_5 if req.hw_pm2_5 is not None else req.pm25
        pm_label = "sensor fisik lokal" if req.hw_pm2_5 is not None else req.pm25_source

        if (pm_val >= 80.0 and req.lst >= 31.0 and req.ndvi <= 0.30) or (req.karhutla_risk and req.karhutla_risk.get("score", 0) >= 55.0):
            risk_info = f" (Indeks Risiko Karhutla: {req.karhutla_risk.get('score')}%, {req.karhutla_risk.get('level')})" if req.karhutla_risk else ""
            return (
                f"⚠️ **Peringatan Kerawanan Karhutla & Asap:** Wilayah berkarakteristik **{req.area}** ini "
                f"terdeteksi memiliki kerentanan kebakaran lahan{risk_info} dengan partikulat PM2.5 **{pm_val:.1f} µg/m³** ({pm_label}), "
                f"suhu permukaan (LST) **{req.lst:.1f}°C**, serta tutupan vegetasi (NDVI) **{req.ndvi:.2f}** (Status: **{req.status}**).\n\n"
                f"- **Pencegahan Rambatan Api:** Bangun sekat bakar hijau (*green firebreak*) menggunakan tanaman tahan api berdaun tebal seperti Sukun dan Nanas Hutan di batas perimeter lahan.\n"
                f"- **Restorasi Lahan / Gambut:** Prioritaskan penanaman spesies pionir tahan genangan dan masam seperti Belangeran dan Jelutung Rawa guna menjaga kelembapan tanah (*rewetting*).\n"
                f"- **Mitigasi Kesehatan Darurat:** Wajibkan masker respirator standar N95/KN95 bagi warga sekitar guna menyaring partikulat jelaga biomassa sub-mikron."
            )

        return (
            f"Wilayah berkarakteristik **{req.area}** ini berstatus prioritas penghijauan **{req.status}** "
            f"dengan konsentrasi PM2.5 sebesar **{pm_val:.1f} µg/m³** ({pm_label}), indeks kehijauan (NDVI) "
            f"**{req.ndvi:.2f}**, serta suhu permukaan (LST) **{req.lst:.1f}°C**.\n\n"
            f"- Prioritaskan penanaman pohon peneduh berkanopi rapat untuk menurunkan suhu mikro permukaan (LST).\n"
            f"- Tambahkan sabuk hijau (green belt) penyerap partikulat PM2.5 dan polutan NO₂ di sekitar koridor aktivitas.\n"
            f"- Optimalkan ruang terbuka dengan vegetasi berlapis (pohon tinggi, perdu, dan penutup tanah) guna mendongkrak indeks NDVI."
        )

    async def llm_generator():
        if settings.llm_provider in ("template", "heuristic"):
            yield f"data: {json.dumps({'content': _build_deterministic_fallback()})}\n\n"
            return

        try:
            # Connect timeout 3 detik (agar fallback cepat jika LLM offline), read timeout 300 detik
            llm_timeout = httpx.Timeout(300.0, connect=3.0)
            async with httpx.AsyncClient(timeout=llm_timeout) as client:
                async with client.stream(
                    "POST",
                    settings.llm_api_url,
                    json={
                        "model": settings.llm_model,
                        "messages": [
                            {"role": "system", "content": "Kamu adalah pakar analisis geospasial. Jawab dengan paragraf yang rapi."},
                            {"role": "user", "content": prompt}
                        ],
                        "temperature": 0.4,
                        "max_tokens": 800,
                        "stream": True
                    }
                ) as resp:
                    if resp.status_code != 200:
                        yield f"data: {json.dumps({'content': _build_deterministic_fallback()})}\n\n"
                        return

                    has_emitted = False
                    async for line in resp.aiter_lines():
                        if not line:
                            continue
                        if line.startswith("data: "):
                            if line == "data: [DONE]":
                                break
                            try:
                                chunk_data = json.loads(line[6:])
                                delta = chunk_data.get("choices", [{}])[0].get("delta", {})
                                content = delta.get("content", "")
                                if content:
                                    has_emitted = True
                                    # Send character chunk directly
                                    yield f"data: {json.dumps({'content': content})}\n\n"
                            except Exception:
                                pass
                    if not has_emitted:
                        yield f"data: {json.dumps({'content': _build_deterministic_fallback()})}\n\n"
        except Exception as e:
            print(f"[Analyze LLM Stream] Using deterministic fallback ({e})")
            yield f"data: {json.dumps({'content': _build_deterministic_fallback()})}\n\n"
            
    return StreamingResponse(llm_generator(), media_type="text/event-stream")

from fastapi import Body

@router.post("/assess-batch")
async def assess_batch(req: dict = Body(...)):
    from app.services.gee_service import get_realtime_batch
    
    locations = req.get("locations", [])
    year = req.get("year", None)
    
    # 1. Fetch NO2 and NDVI for all points in one GEE call
    points_dict = [{"id": str(p.get("id")), "lat": float(p.get("lat")), "lon": float(p.get("lon"))} for p in locations if p.get("id")]
    batch_data = await get_realtime_batch(points_dict, year=year)

    
    rf = get_predictor()
    results = {}
    
    for p in locations:
        loc_id = str(p.get("id"))
        lat = float(p.get("lat"))
        lon = float(p.get("lon"))
        
        data = batch_data.get(loc_id, {})
        # fallback if masked
        ndvi_raw = data.get('ndvi', 0.3)
        no2_val = data.get('no2', 40.0)
        
        pm25_val = no2_val
        area_type = data.get('area_type', 'unknown')
        if area_type == 'unknown' or not area_type:
            area_type = classify_area_type(lat, lon)
            
        ndvi_val = _adjust_ndvi(ndvi_raw, area_type)
        
        features = _build_features(pm25_val, ndvi_val, area_type)
        rf_result = rf.predict(features)
        
        modifier_result = apply_modifiers(
            rf_score=rf_result["score"],
            pm25=pm25_val,
            ndvi=ndvi_val,
            area_type=area_type,
            lat=lat,
            lon=lon,
            nearest_station_km=0,
            return_breakdown=True,
        )
        
        results[loc_id] = {
            "green_priority_score": modifier_result["final_score"],
            "status": modifier_result["status"],
            "area_type": area_type
        }
        
    return {"success": True, "data": results}
