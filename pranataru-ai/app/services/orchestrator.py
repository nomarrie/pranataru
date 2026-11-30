"""
LLM Orchestrator — generates final output from scorer + vision + context.

If LLM is unavailable, falls back to template-based reasoning.
"""

import json
import os
import re
import httpx
from datetime import datetime, timezone
from pydantic import BaseModel, ValidationError
from app.schemas.models import PredictRequest, PredictResponseData, Recommendation, Co2Estimation
from app.services.predictor import RFPredictor
from app.config import settings
from app.services.external_data_service import search_gbif_occurrences
from app.services.confidence_scorer import rank_and_sort_plants


class LlmOrchestratorOutput(BaseModel):
    score: float
    status: str
    reasoning: str
    recommendations: list[Recommendation]
    co2_estimation: Co2Estimation | None = None
    saran_aksi: str = ""

# PLANT_LOOKUP removed in favor of dynamic JSON loading

_BALI_PLANTS_CACHE = None


def _load_bali_plants() -> list[dict]:
    global _BALI_PLANTS_CACHE
    if _BALI_PLANTS_CACHE is not None:
        return _BALI_PLANTS_CACHE
    path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "data", "bali_plants.json"))
    try:
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        _BALI_PLANTS_CACHE = payload.get("plants", [])
    except Exception as exc:
        print(f"[PlantCatalog] Failed to load Bali plant catalog: {exc}")
        _BALI_PLANTS_CACHE = []
    return _BALI_PLANTS_CACHE


def _status_category_bonus(status: str, category: str, area_type: str) -> float:
    if area_type == "pantai" and category == "pantai":
        return 18
    if area_type == "hutan" and category == "konservasi":
        return 18
    if status == "Tinggi" and category in {"peneduh", "konservasi"}:
        return 16
    if status == "Sedang" and category in {"peneduh", "buah", "konservasi"}:
        return 13
    if status == "Rendah" and category in {"hias", "herbal", "buah"}:
        return 11
    return 0


def _plant_area_matches(plant: dict, area_type: str) -> bool:
    areas = plant.get("area", [])
    if area_type in areas:
        return True
    if area_type == "kota" and "kota" in areas:
        return True
    if area_type == "hutan" and "desa" in areas:
        return True
    return False


def _bali_plant_candidates(area_type: str, status: str, elevation: float, water: float, lst: float, limit: int = 4) -> list[dict]:
    plants = _load_bali_plants()
    if not plants:
        return []

    def sentence(text: str) -> str:
        text = text or ""
        return text if text.endswith((".", "!", "?")) else f"{text}."

    scored = []
    for plant in plants:
        area_score = 42 if _plant_area_matches(plant, area_type) else 0
        category_score = _status_category_bonus(status, plant.get("category", ""), area_type)
        carbon_score = min(20, (float(plant.get("co2PerYear", 0) or 0) / 100) * 20)
        small_space_score = 8 if area_type == "kota" and float(plant.get("spaceM2", 99) or 99) <= 1.5 else 0
        direct_use_score = 8 if area_type in plant.get("area", []) else 0
        
        # SMART FILTERING based on Satellite Data
        env_score = 0
        areas_tags = plant.get("area", [])
        categories = plant.get("category", "")
        # Elevation logic
        if elevation > 600 and ("pegunungan" in areas_tags or "desa" in areas_tags):
            env_score += 20
        # Water/Coastal logic
        if water > 5 and ("pantai" in areas_tags or "pantai" in categories):
            env_score += 25
        # Hot area logic
        if lst > 32 and ("pantai" in areas_tags or "urban" in areas_tags):
            env_score += 10
            
        suitability = round(area_score + category_score + carbon_score + small_space_score + direct_use_score + env_score, 1)
        scored.append((suitability, float(plant.get("co2PerYear", 0) or 0), plant))

    scored.sort(key=lambda item: (-item[0], -item[1]))
    candidates = []
    for suitability, _co2, plant in scored[:limit]:
        reason_parts = []
        if plant.get("manfaat"):
            reason_parts.append(sentence(plant["manfaat"]))
        if _plant_area_matches(plant, area_type):
            reason_parts.append(f"Cocok untuk konteks {area_type}.")

        # Add dynamic reasons
        if elevation > 600 and ("pegunungan" in plant.get("area", []) or "desa" in plant.get("area", [])):
            reason_parts.append("Toleran suhu dingin dataran tinggi.")
        if water > 5 and "pantai" in plant.get("area", []):
            reason_parts.append("Toleran genangan air / ekosistem perairan.")

        if (
            status == "Tinggi"
            and (float(plant.get("co2PerYear", 0) or 0) >= 45 or plant.get("category") in {"peneduh", "konservasi", "pantai"})
        ):
            reason_parts.append("Diprioritaskan karena kontribusi peneduh/karbon lebih tinggi.")
        if plant.get("tips"):
            reason_parts.append(f"Tips: {sentence(plant['tips'])}")

        candidates.append({
            "nama": plant.get("nama", ""),
            "namaLatin": plant.get("namaLatin", ""),
            "co2KgPerTahun": float(plant.get("co2PerYear", 0) or 0),
            "alasan": " ".join(reason_parts),
            "suitability_score": min(suitability, 100),
            "source": "bali_plants_dynamic",
            # pass raw fields for confidence scoring
            "area": plant.get("area", []),
            "category": plant.get("category", ""),
            "lingkungan": plant.get("lingkungan", ""),
        })

    # ── Confidence scoring + ranking 1..N ────────────────────────────────────
    area_str = area_type
    # Estimasi soil/moisture dari status untuk template fallback
    soil_hint = "kering" if status == "Tinggi" else "lembab sedang"
    moist_hint = "kering" if status == "Tinggi" else "lembab sedang"
    elev_hint = float(elevation)

    candidates_ranked = rank_and_sort_plants(
        plants=candidates,
        area_type=area_str,
        soil_desc=soil_hint,
        moist_desc=moist_hint,
        elevation=elev_hint,
        endorsed_names=set(),
    )
    return candidates_ranked


def _get_plant_candidates(area_type: str, status: str, elevation: float = 0, water: float = 0, lst: float = 27) -> list[dict]:
    """Get plant candidates for area + status using dynamic JSON and satellite features."""
    return _bali_plant_candidates(area_type, status, elevation, water, lst)


def _generate_template_reasoning(rf_result: dict, area_type: str, features: dict) -> dict:
    """Template-based fallback when LLM is unavailable."""
    score = rf_result["score"]
    status = rf_result["status"]
    pm25 = features.get("pm25_avg", 0)
    ndvi = features.get("ndvi_value", 0)

    pm25_desc = "baik" if pm25 <= 50 else "sedang" if pm25 <= 100 else "tinggi"
    ndvi_desc = "baik" if ndvi >= 0.5 else "cukup" if ndvi >= 0.2 else "rendah"

    parts = [
        f"PM2.5 rata-rata {pm25:.1f} µg/m³ ({pm25_desc}).",
        f"NDVI {ndvi:.2f} (vegetasi {ndvi_desc}).",
    ]
    if area_type != "unknown":
        parts.append(f"Area terdeteksi sebagai {area_type}.")

    if status == "Tinggi":
        parts.append("Prioritas penghijauan tinggi — butuh intervensi segera.")
    elif status == "Sedang":
        parts.append("Kondisi cukup, penghijauan tambahan akan membantu.")
    else:
        parts.append("Kondisi lingkungan terjaga.")

    slope_val = features.get("slope")
    water_val = features.get("water")
    lst_val = features.get("lst")
    plants = _get_plant_candidates(
        area_type, 
        status, 
        elevation=slope_val.get("elevation", 0) if isinstance(slope_val, dict) else float(features.get("elevation", 0) or 0), 
        water=water_val.get("occurrence", 0) if isinstance(water_val, dict) else 0.0, 
        lst=lst_val.get("value", 27) if isinstance(lst_val, dict) else 27.0,
    )
    total_co2 = sum(p["co2KgPerTahun"] for p in plants) * 0.8

    return {
        "score": score,
        "status": status,
        "reasoning": " ".join(parts),
        "recommendations": [
            Recommendation(**p) for p in plants
        ],
        "co2_estimation": Co2Estimation(total_per_year=round(total_co2, 1), methodology="Estimasi berdasarkan jenis tanaman dengan survival rate 80%."),
        "saran_aksi": f"Lakukan penanaman di area {area_type} dengan prioritas {status.lower()}.",
    }


def _build_llm_prompt(req: PredictRequest, rf_result: dict, area_type: str) -> str:
    """Build prompt for LLM orchestrator."""
    fi_str = json.dumps(rf_result.get("feature_importance", {}), indent=2)
    features_str = json.dumps(req.features, indent=2)
    plants_str = json.dumps([p.model_dump() for p in req.plant_candidates], indent=2) if req.plant_candidates else "[]"
    external_context_str = json.dumps(req.external_context or {}, indent=2)

    return f"""Kamu adalah asisten AI PranaTaru — sistem rekomendasi penghijauan berbasis data lingkungan.

## Input Data

**Lokasi:** {req.location_id}
**Area Type:** {area_type}
**Hasil Scorer Tabular:**
- Score: {rf_result['score']}
- Status: {rf_result['status']}
- Feature Importance: {fi_str}

**Data Sensor:**
{features_str}

**Konteks Data Eksternal (provenance, boleh kosong):**
{external_context_str}

**Kandidat Tanaman:**
{plants_str}

## Tugas

1. Gunakan **score tabular sebagai skor final utama**; jangan mengubah skor lebih dari ±3 poin kecuali konteks area/foto sangat kuat
2. Tulis **reasoning** alami (2-3 kalimat) menjelaskan kenapa skor tersebut
3. Pilih 1-2 tanaman dari kandidat yang PALING COCOK untuk lokasi ini, sertakan **alasan spesifik**
4. Beri **saran aksi** praktis (1 kalimat, bahasa Indonesia natural)
5. Hitung estimasi total serapan CO₂ per tahun untuk tanaman yang dipilih
6. Jika data eksternal tersedia, sebutkan secara ringkas sebagai konteks pendukung, bukan sebagai kebenaran absolut

## Format Output

Kembalikan JSON valid (tanpa markdown, tanpa backticks):
{{
  "score": <float>,
  "status": "<Rendah/Sedang/Tinggi>",
  "reasoning": "<string>",
  "recommendations": [
    {{"nama": "<string>", "namaLatin": "<string>", "alasan": "<string>", "co2KgPerTahun": <float>}}
  ],
  "co2_estimation": {{"total_per_year": <float>, "methodology": "<string>"}},
  "saran_aksi": "<string>"
}}"""


def _parse_json_object(content: str) -> dict | None:
    content = re.sub(r"<think>.*?</think>", "", content or "", flags=re.DOTALL).strip()
    try:
        return json.loads(content)
    except Exception:
        pass
    json_match = re.search(r'\{.*\}', content, re.DOTALL)
    if not json_match:
        return None
    try:
        return json.loads(json_match.group())
    except Exception:
        return None


def _validate_llm_result(raw: dict | None) -> LlmOrchestratorOutput | None:
    if not raw:
        return None
    try:
        result = LlmOrchestratorOutput(**raw)
        if result.status not in ("Rendah", "Sedang", "Tinggi"):
            return None
        result.score = max(0, min(100, round(float(result.score), 1)))
        return result
    except (ValidationError, TypeError, ValueError):
        return None


async def _call_anthropic_api(prompt: str) -> dict | None:
    """Call Anthropic-compatible Messages API. Returns parsed dict or None."""
    if not settings.llm_api_key:
        return None

    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
            resp = await client.post(
                settings.llm_api_url,
                headers={
                    "x-api-key": settings.llm_api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": settings.llm_model,
                    "max_tokens": 1024,
                    "messages": [
                        {"role": "user", "content": prompt}
                    ],
                },
            )
            if resp.status_code != 200:
                return None

            data = resp.json()
            content = data.get("content", [{}])[0].get("text", "")
            return _parse_json_object(content)

    except Exception as e:
        print(f"[LLM] Error: {e}")
        return None


async def _call_ollama_api(prompt: str) -> dict | None:
    """Call local Ollama chat API. Returns parsed dict or None."""
    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
            resp = await client.post(
                settings.llm_api_url,
                json={
                    "model": settings.llm_model,
                    "stream": False,
                    "format": "json",
                    "messages": [
                        {
                            "role": "system",
                            "content": "Kamu hanya mengembalikan JSON valid sesuai schema user. Jangan pakai markdown atau tag <think>.",
                        },
                        {"role": "user", "content": prompt},
                    ],
                },
            )
        if resp.status_code != 200:
            return None
        data = resp.json()
        content = data.get("message", {}).get("content") or data.get("response", "")
        return _parse_json_object(content)
    except Exception as e:
        print(f"[Ollama] Error: {e}")
        return None


async def _call_openai_compat_api(prompt: str) -> dict | None:
    """Call llama.cpp/vLLM/LM Studio OpenAI-compatible chat completions."""
    headers = {"content-type": "application/json"}
    if settings.llm_api_key:
        headers["authorization"] = f"Bearer {settings.llm_api_key}"

    base_payload = {
        "model": settings.llm_model,
        "messages": [
            {
                "role": "system",
                "content": "Kamu hanya mengembalikan JSON valid sesuai schema user. Jangan pakai markdown atau tag <think>.",
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 2048,
    }

    payloads = [
        {**base_payload, "response_format": {"type": "json_object"}},
        base_payload,
    ]

    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
            for payload in payloads:
                resp = await client.post(settings.llm_api_url, headers=headers, json=payload)
                if resp.status_code != 200:
                    continue
                data = resp.json()
                content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                parsed = _parse_json_object(content)
                if parsed:
                    return parsed
        return None
    except Exception as e:
        print(f"[OpenAI-Compatible LLM] Error: {repr(e)}")
        return None


async def _call_llm_api(prompt: str) -> tuple[LlmOrchestratorOutput | None, str]:
    provider = settings.llm_provider.lower()
    if provider == "template":
        return None, "template"

    if provider == "anthropic":
        raw = await _call_anthropic_api(prompt)
        result = _validate_llm_result(raw)
        if result:
            return result, "anthropic"
        retry_raw = await _call_anthropic_api(prompt + "\n\nULANGI: kembalikan JSON valid saja tanpa markdown.")
        return _validate_llm_result(retry_raw), "anthropic"

    if provider in ("llama_cpp", "openai_compat", "vllm", "lmstudio"):
        raw = await _call_openai_compat_api(prompt)
        result = _validate_llm_result(raw)
        if result:
            return result, provider
        return None, provider

    raw = await _call_ollama_api(prompt)
    result = _validate_llm_result(raw)
    if result:
        return result, "ollama"
    retry_raw = await _call_ollama_api(prompt + "\n\nULANGI: kembalikan JSON valid saja tanpa markdown.")
    return _validate_llm_result(retry_raw), "ollama"


def _determine_area_type(req: PredictRequest) -> str:
    """Determine area type from features or image."""
    # Try from features (one-hot)
    feature_to_area = {
        "area_type_urban": "kota",
        "area_type_kota": "kota",
        "area_type_hotel": "kota",
        "area_type_pantai": "pantai",
        "area_type_desa": "desa",
        "area_type_hutan": "hutan",
    }
    for feature_name, area_type in feature_to_area.items():
        if req.features.get(feature_name, 0) == 1:
            return area_type
    return "unknown"


async def orchestrate(req: PredictRequest, rf_predictor: RFPredictor, clip_result: dict | None = None) -> PredictResponseData:
    """Orchestrate: tabular scorer → (vision) → LLM → final output."""
    # Step 1: tabular scorer predict
    rf_result = rf_predictor.predict(req.features)
    scorer_type = rf_predictor.get_metrics().get("model_type", "tabular-scorer")

    # Step 2: Area type
    area_type = clip_result.get("area_type") if clip_result else _determine_area_type(req)
    area_conf = clip_result.get("confidence") if clip_result else None
    vision_source = clip_result.get("source") if clip_result else None
    vision_reasoning = clip_result.get("reasoning") if clip_result else None

    # Step 3: Merge plant candidates
    if not req.plant_candidates:
        plants = _get_plant_candidates(
            area_type, 
            rf_result["status"],
            elevation=req.features.get("elevation", 0),
            water=req.features.get("water", 0),
            lst=req.features.get("lst", 27)
        )
        req.plant_candidates = [
            PlantCandidate(**p) for p in plants
        ]

    # Validasi Aktual dengan GBIF
    if req.external_context is None:
        req.external_context = {}
    gbif_info = []
    for p in req.plant_candidates[:2]:
        if p.namaLatin:
            try:
                gbif_res = await search_gbif_occurrences(p.namaLatin, "ID", True, 5)
                if gbif_res and "data" in gbif_res:
                    count = gbif_res["data"].get("count", 0)
                    if count > 0:
                        gbif_info.append(f"{p.namaLatin} ({p.nama}): {count} temuan (GBIF).")
            except Exception:
                pass
    if gbif_info:
        req.external_context["gbif_validation"] = "Bukti spesies nyata di Indonesia (GBIF): " + " | ".join(gbif_info)

    # Step 4: Try LLM (skipped on high-frequency background sensor scoring ticks so interactive chat/analyze stay responsive)
    if req.skip_llm:
        llm_result, llm_provider = None, "template"
    else:
        prompt = _build_llm_prompt(req, rf_result, area_type)
        llm_result, llm_provider = await _call_llm_api(prompt)
    llm_used = llm_result is not None

    # Step 5: Build response
    if llm_used and llm_result:
        return PredictResponseData(
            score=llm_result.score,
            status=llm_result.status,
            reasoning=llm_result.reasoning,
            recommendations=llm_result.recommendations,
            co2_estimation=llm_result.co2_estimation,
            saran_aksi=llm_result.saran_aksi,
            feature_importance=rf_result["feature_importance"],
            model_version=f"{scorer_type} + {settings.llm_model}",
            area_type=area_type,
            area_confidence=area_conf,
            llm_used=True,
            score_source=f"scorer+{llm_provider}",
            vision_source=vision_source,
            vision_reasoning=vision_reasoning,
            computed_at=datetime.now(timezone.utc).isoformat(),
        )

    # Fallback: template
    fallback = _generate_template_reasoning(rf_result, area_type, req.features)
    return PredictResponseData(
        **fallback,
        feature_importance=rf_result["feature_importance"],
        model_version=f"{scorer_type} (template)",
        area_type=area_type,
        area_confidence=area_conf,
        llm_used=False,
        score_source="scorer+template",
        vision_source=vision_source,
        vision_reasoning=vision_reasoning,
        computed_at=datetime.now(timezone.utc).isoformat(),
    )


from app.schemas.models import PlantCandidate
