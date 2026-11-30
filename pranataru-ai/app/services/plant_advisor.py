"""
Plant Advisor — uses journal data (main_info.txt) as the sole source of plant knowledge.

Flow:
  1. get_advice()    → CLIP image analysis only → returns conditions (NO pre-loaded plants)
  2. get_llm_saran() → loads relevant journal context → LLM picks plants + writes reasoning
  3. /plant-advice-llm endpoint returns saran_umum + recommendations + journal_sources
"""

import json
import os
import difflib
from typing import Optional
from app.config import settings
from app.services.orchestrator import _call_ollama_api, _call_openai_compat_api, _call_anthropic_api
from app.services.journal_context import get_journal_context_for_plants, get_journal_context_for_area

_HERE = os.path.dirname(__file__)


# ---------------------------------------------------------------------------
# LLM caller (raw dict response)
# ---------------------------------------------------------------------------

async def _call_llm_raw(prompt: str) -> dict | None:
    """Call LLM and return raw parsed dict (not just saran_umum)."""
    provider = settings.llm_provider.lower()
    if provider == "template":
        return None

    full_raw = None
    if provider == "anthropic":
        full_raw = await _call_anthropic_api(prompt)
    elif provider in ("llama_cpp", "openai_compat", "vllm", "lmstudio"):
        full_raw = await _call_openai_compat_api(prompt)
    else:
        full_raw = await _call_ollama_api(prompt)

    if full_raw and isinstance(full_raw, dict):
        return full_raw

    # Single retry
    if provider == "anthropic":
        full_raw = await _call_anthropic_api(prompt + "\n\nULANGI: kembalikan JSON valid saja.")
    elif provider in ("llama_cpp", "openai_compat", "vllm", "lmstudio"):
        full_raw = await _call_openai_compat_api(prompt + "\n\nULANGI: kembalikan JSON valid saja.")
    else:
        full_raw = await _call_ollama_api(prompt + "\n\nULANGI: kembalikan JSON valid saja.")

    return full_raw if isinstance(full_raw, dict) else None


# ---------------------------------------------------------------------------
# get_llm_saran: full reasoning + plant picks from journal
# ---------------------------------------------------------------------------

async def get_llm_saran(
    area_type: str,
    soil_desc: str,
    sun_desc: str,
    moist_desc: str,
    top_plants: list,  # kept for API compat, not used (we use journal instead)
    elevation: float = 0.0,
) -> dict | None:
    """
    Minta LLM untuk:
    1. Menulis analisis singkat kondisi lahan
    2. Memilih 3-5 tanaman dari data jurnal yang paling cocok
    3. Menjelaskan alasan ilmiah per tanaman (menyebut jurnal)
    4. Mengembalikan sources per tanaman

    Kemudian semua rekomendasi di-rank + diberi confidence score (1..N).
    """
    # Ambil 10 tanaman secara acak berdasarkan area (JSON)
    journal_context, selected_plants = get_journal_context_for_area(area_type, num_samples=10)

    if not selected_plants:
        journal_context = "Data jurnal tidak tersedia."

    cond_text = f"Tipe area: {area_type}"
    if soil_desc != "unknown": cond_text += f"\n- Tanah: {soil_desc}"
    if sun_desc != "unknown": cond_text += f"\n- Cahaya: {sun_desc}"
    if moist_desc != "unknown": cond_text += f"\n- Kelembaban: {moist_desc}"

    prompt = f"""Kamu adalah botani AI. Respon HARUS MENGGUNAKAN JSON VALID SAJA.
Kondisi lahan saat ini: {cond_text}

{journal_context}

## Tugas:
1. HANYA kembalikan JSON valid. DILARANG menulis teks apapun selain JSON.
2. DILARANG MENGGUNAKAN MARKDOWN (seperti **bold** atau *italic*). Tulis plain text biasa.
3. Proses dan evaluasi KESEPULUH (10) tanaman dari daftar di atas. Jangan ada yang dikurangi.
4. Berikan alasan ilmiah spesifik (2-3 kalimat) merujuk pada penjelasan jurnal untuk masing-masing tanaman tersebut.

Format JSON yang Diharapkan:
{{
  "saran_umum": "<Analisis kondisi lahan dalam 2-3 kalimat>",
  "recommendations": [
    {{
      "nama": "<nama tanaman persis seperti di daftar>",
      "alasan": "<2-3 kalimat alasan spesifik merujuk penjelasan/manfaat dari daftar>",
      "lingkungan_sesuai": "<kondisi lingkungan kecocokannya>"
    }}
  ]
}}"""

    raw = await _call_llm_raw(prompt)
    if not raw or (not raw.get("saran_umum") and not raw.get("recommendations")):
        # Fallback deterministik berbasis data jurnal ilmiah ketika LLM offline atau mode template
        raw = {
            "saran_umum": (
                f"Berdasarkan evaluasi kondisi lahan ({area_type}, tanah {soil_desc}, "
                f"cahaya {sun_desc}, kelembaban {moist_desc}), berikut kandidat tanaman terbaik "
                f"dari literatur jurnal ilmiah."
            ),
            "recommendations": [
                {
                    "nama": p["nama"],
                    "alasan": p.get("penjelasan") or p.get("manfaat") or f"Sesuai untuk kondisi lingkungan {area_type}.",
                    "lingkungan_sesuai": p.get("lingkungan", area_type),
                }
                for p in selected_plants
            ],
        }

    saran = raw.get("saran_umum", "")
    recs_llm = raw.get("recommendations", [])

    # Merge data dari LLM dengan data JSON (menambahkan image_url, dll)
    final_recs = []
    sources = []

    # Buat map dari 10 tanaman untuk pencarian cepat
    plant_names_lower = {p["nama"].lower(): p for p in selected_plants}

    # Set nama tanaman yang LLM pilih (untuk bonus endorsement di scorer)
    endorsed_names = set()
    for r in recs_llm:
        endorsed_names.add((r.get("nama") or "").lower().strip())

    for r in recs_llm:
        nama_llm = r.get("nama", "").lower().strip()
        matched_plant = None

        # 1. Exact match
        if nama_llm in plant_names_lower:
            matched_plant = plant_names_lower[nama_llm]

        # 2. Partial match
        if not matched_plant:
            for p_name, p_data in plant_names_lower.items():
                if p_name in nama_llm or nama_llm in p_name:
                    matched_plant = p_data
                    break

        # 3. Fuzzy match (difflib)
        if not matched_plant:
            matches = difflib.get_close_matches(nama_llm, plant_names_lower.keys(), n=1, cutoff=0.5)
            if matches:
                matched_plant = plant_names_lower[matches[0]]

        if matched_plant:
            final_recs.append({
                "nama": matched_plant["nama"],
                "namaLatin": matched_plant.get("namaLatin", ""),
                "alasan": r.get("alasan", matched_plant.get("penjelasan", "")),
                "lingkungan_sesuai": r.get("lingkungan_sesuai", matched_plant.get("lingkungan", "")),
                "jurnal": matched_plant.get("jurnal", ""),
                "pdf": matched_plant.get("pdf", ""),
                "image_url": matched_plant.get("image_url", None),
                "co2KgPerTahun": float(matched_plant.get("co2KgPerTahun", 0) or 0),
                # Raw lingkungan data for confidence scoring
                "_lingkungan_raw": matched_plant.get("lingkungan", ""),
                "_area_type_raw": matched_plant.get("area_type", ""),
            })
            if matched_plant.get("jurnal"):
                sources.append({
                    "nama": matched_plant["nama"],
                    "jurnal": matched_plant["jurnal"],
                    "pdf": matched_plant.get("pdf", "")
                })
        else:
            # Fallback jika LLM ngarang nama di luar list 10
            final_recs.append({
                **r,
                "co2KgPerTahun": 0.0,
            })

    # ── Confidence scoring + ranking untuk SEMUA tanaman (1..N) ──────────────
    from app.services.confidence_scorer import rank_and_sort_plants

    final_recs_ranked = rank_and_sort_plants(
        plants=final_recs,
        area_type=area_type,
        soil_desc=soil_desc,
        sun_desc=sun_desc,
        moist_desc=moist_desc,
        elevation=elevation,
        endorsed_names=endorsed_names,
    )

    # Bersihkan field internal sebelum return
    for plant in final_recs_ranked:
        plant.pop("_lingkungan_raw", None)
        plant.pop("_area_type_raw", None)

    return {
        "saran_umum": saran,
        "recommendations": final_recs_ranked,
        "sources": sources,
    }



# ---------------------------------------------------------------------------
# get_advice: CLIP only — no more bali_plants.json
# ---------------------------------------------------------------------------

_soil_map = {
    "dry barren soil with no vegetation": "Tanah kering dan gundul",
    "fertile dark soil with rich organic matter": "Tanah subur dengan kandungan organik tinggi",
    "rocky soil with stones and pebbles": "Tanah berbatu",
    "sandy soil like beach sand": "Tanah berpasir",
    "clay soil that is sticky when wet": "Tanah liat",
    "red laterite soil common in tropics": "Tanah laterit merah",
    "compacted soil from foot traffic": "Tanah padat",
}
_sun_map = {
    "direct bright sunlight shining on ground": "sinar matahari langsung (full sun)",
    "partial shade with dappled sunlight through trees": "teduh sebagian",
    "full shade with no direct sunlight, dark area": "teduh penuh (tidak kena sinar langsung)",
    "overcast cloudy lighting conditions": "kondisi mendung",
}
_moist_map = {
    "dry dusty environment with no water": "kering",
    "moderate moisture, normal soil moisture": "lembab sedang",
    "wet damp environment, water visible or recent rain": "basah/lembab",
    "irrigated garden soil, clearly watered regularly": "terawat dengan irigasi",
}


async def get_advice(
    clip_result: dict,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    skip_llm: bool = False,
) -> dict:
    """
    Analisis kondisi dari CLIP result.
    Mengembalikan conditions saja — rekomendasi tanaman akan datang dari /plant-advice-llm.
    """
    area_type = clip_result.get("area_type", "unknown")

    soil_raw = clip_result.get("soil", "")
    sun_raw = clip_result.get("sunlight", "")
    moist_raw = clip_result.get("moisture", "")

    soil_desc = _soil_map.get(soil_raw, soil_raw or "tidak diketahui")
    sun_desc = _sun_map.get(sun_raw, sun_raw or "")
    moist_desc = _moist_map.get(moist_raw, moist_raw or "")

    # Template fallback saran_umum (jika LLM tidak dipakai)
    saran_parts = [
        f"Dari foto, area terdeteksi sebagai {area_type} dengan {sun_desc}.",
        f"Kondisi tanah: {soil_desc}. Tingkat kelembaban: {moist_desc}.",
    ]
    if "kering" in soil_desc.lower() or "kering" in moist_desc.lower():
        saran_parts.append("Pilih tanaman tahan kekeringan seperti Cemara Laut, Ketapang, atau Waru.")
    if "pantai" in area_type:
        saran_parts.append("Area pantai — pilih tanaman tahan salinitas seperti Cemara Laut atau Katang-katang.")

    return {
        "area_type": area_type,
        "area_confidence": clip_result.get("confidence", 0),
        "conditions": {
            "soil": soil_raw,
            "soil_confidence": clip_result.get("soil_confidence", 0),
            "sunlight": sun_raw,
            "moisture": moist_raw,
            "ground": clip_result.get("ground", "unknown"),
        },
        "soil_desc": soil_desc,
        "sun_desc": sun_desc,
        "moist_desc": moist_desc,
        # Kosong — akan diisi oleh LLM response
        "top_plants": [],
        "by_category": {},
        "saran_umum": "\n".join(saran_parts),
        "journal_sources": [],
        "recommendations": [],
        "region": "Bali",
        "data_source": "clip_analysis+jurnal_ilmiah",
    }
