"""
Confidence Scorer — Menghitung persentase kecocokan tanaman dengan kondisi lingkungan.

Digunakan oleh plant_advisor.py dan orchestrator.py untuk:
- Memberi confidence score (0–100%) per tanaman
- Mensortir rekomendasi dari yang paling cocok
- Memberi ranking (1 = paling cocok, N = paling tidak cocok)

Formula:
  confidence = area_score + soil_score + moisture_score + sunlight_score + elevation_score + llm_bonus
  Total max  = 40 + 15 + 15 + 10 + 10 + 10 = 100
"""

from __future__ import annotations
import re


# ── Keyword mapping: kondisi aktual → keywords yang ada di data tanaman ──────

# Area type mappings
_AREA_KEYWORDS: dict[str, list[str]] = {
    "pantai":   ["pantai", "pesisir", "laut", "salinitas", "mangrove", "coastal"],
    "kota":     ["kota", "urban", "jalan", "gedung", "taman kota", "perkotaan", "rth"],
    "hutan":    ["hutan", "konservasi", "teduh", "naungan", "tropis"],
    "desa":     ["desa", "kebun", "ladang", "pedesaan", "pertanian", "tegalan"],
    "lahan_kosong": ["lahan", "terbuka", "revegetasi", "pionir", "kering"],
    "tegalan":  ["tegalan", "kering", "ladang", "pertanian"],
    "gurun":    ["kering", "tahan kering", "xerofit", "arid"],
    "industrial": ["tahan polusi", "filter udara", "kota", "perkotaan"],
    "unknown":  [],
}

# Soil condition mappings
_SOIL_KEYWORDS: dict[str, list[str]] = {
    "Tanah kering dan gundul":           ["kering", "miskin", "gersang", "tandus"],
    "Tanah subur dengan kandungan organik tinggi": ["subur", "organik", "lembab", "humus"],
    "Tanah berbatu":                     ["berbatu", "berpasir", "drainase", "terbuka"],
    "Tanah berpasir":                    ["berpasir", "pantai", "pasir", "drainase"],
    "Tanah liat":                        ["liat", "berat", "lembab", "retensi"],
    "Tanah laterit merah":               ["laterit", "tropis", "asam", "merah"],
    "Tanah padat":                       ["padat", "kompak", "urban", "keras"],
    # fallback jika key tidak match persis
    "kering":   ["kering", "miskin", "gersang"],
    "subur":    ["subur", "organik", "humus"],
    "berbatu":  ["berbatu", "berpasir"],
    "berpasir": ["berpasir", "pantai", "pasir"],
}

# Moisture mappings
_MOISTURE_KEYWORDS: dict[str, list[str]] = {
    "kering":                 ["kering", "xerofit", "tahan kering", "kemarau"],
    "lembab sedang":          ["lembab", "sedang", "normal", "optimal"],
    "basah/lembab":           ["basah", "lembab", "air", "rawa"],
    "terawat dengan irigasi": ["irigasi", "terawat", "taman", "budidaya"],
    # partial
    "lembab":                 ["lembab", "sedang"],
    "basah":                  ["basah", "air"],
    "irigasi":                ["irigasi", "taman"],
}

# Sunlight mappings
_SUNLIGHT_KEYWORDS: dict[str, list[str]] = {
    "sinar matahari langsung (full sun)": ["full sun", "matahari penuh", "terbuka", "panas", "cahaya penuh"],
    "teduh sebagian":                     ["teduh", "partial", "naungan sebagian", "semi"],
    "teduh penuh (tidak kena sinar langsung)": ["teduh", "naungan", "shade", "pohon"],
    "kondisi mendung":                    ["adaptif", "segala", "toleran"],
}

# Elevation thresholds (in meters)
_ELEVATION_RANGES = {
    "dataran_rendah":  (0, 300),
    "dataran_sedang":  (300, 800),
    "dataran_tinggi":  (800, 3000),
}


def _keyword_match(text: str, keywords: list[str]) -> bool:
    """Return True jika ada keyword yang ditemukan dalam text (case-insensitive)."""
    if not text:
        return False
    text_lower = text.lower()
    return any(kw.lower() in text_lower for kw in keywords)


def _compute_area_score(plant_env: str, area_type: str) -> float:
    """
    Hitung area match score (0–40).
    40 = perfect match, 20 = partial match, 0 = no match
    """
    if not area_type or area_type == "unknown":
        return 20.0  # neutral jika area tidak diketahui

    keywords = _AREA_KEYWORDS.get(area_type.lower(), [])
    if not keywords:
        return 15.0

    if _keyword_match(plant_env, keywords):
        return 40.0

    # Partial: cek apakah ada overlap dengan area_type string langsung
    if area_type.lower() in (plant_env or "").lower():
        return 35.0

    return 5.0  # no match


def _compute_soil_score(plant_env: str, soil_desc: str) -> float:
    """
    Hitung soil match score (0–15).
    """
    if not soil_desc or soil_desc in ("unknown", "-", ""):
        return 7.5  # neutral

    # Cari keywords untuk soil_desc ini
    keywords = None
    for key, kws in _SOIL_KEYWORDS.items():
        if key.lower() in soil_desc.lower() or soil_desc.lower() in key.lower():
            keywords = kws
            break

    if not keywords:
        # Fallback: pakai kata-kata dari soil_desc sendiri
        keywords = [w for w in soil_desc.lower().split() if len(w) > 3]

    if keywords and _keyword_match(plant_env, keywords):
        return 15.0

    return 3.0


def _compute_moisture_score(plant_env: str, moist_desc: str) -> float:
    """
    Hitung moisture match score (0–15).
    """
    if not moist_desc or moist_desc in ("unknown", "-", ""):
        return 7.5  # neutral

    keywords = None
    for key, kws in _MOISTURE_KEYWORDS.items():
        if key.lower() in moist_desc.lower() or moist_desc.lower() in key.lower():
            keywords = kws
            break

    if not keywords:
        keywords = [w for w in moist_desc.lower().split() if len(w) > 3]

    if keywords and _keyword_match(plant_env, keywords):
        return 15.0

    return 3.0


def _compute_sunlight_score(plant_env: str, sun_desc: str) -> float:
    """
    Hitung sunlight match score (0–10).
    """
    if not sun_desc or sun_desc in ("unknown", "-", ""):
        return 5.0  # neutral

    keywords = None
    for key, kws in _SUNLIGHT_KEYWORDS.items():
        if key.lower() in sun_desc.lower() or sun_desc.lower() in key.lower():
            keywords = kws
            break

    if not keywords:
        keywords = [w for w in sun_desc.lower().split() if len(w) > 3]

    if keywords and _keyword_match(plant_env, keywords):
        return 10.0

    return 2.0


def _compute_elevation_score(plant_env: str, elevation: float) -> float:
    """
    Hitung elevation match score (0–10).
    """
    if elevation <= 0:
        return 5.0  # neutral

    if elevation < 300:
        zone = "dataran rendah"
        keywords = ["dataran rendah", "pantai", "kota", "pesisir", "lowland"]
    elif elevation < 800:
        zone = "dataran sedang"
        keywords = ["dataran sedang", "bukit", "medium", "sedang"]
    else:
        zone = "dataran tinggi"
        keywords = ["dataran tinggi", "pegunungan", "highland", "dingin", "gunung"]

    if _keyword_match(plant_env, keywords):
        return 10.0

    # Partial: cek apakah tanaman menyebutkan adaptif / toleran
    if _keyword_match(plant_env, ["adaptif", "toleran", "segala"]):
        return 7.0

    return 2.0


def compute_confidence(
    plant: dict,
    area_type: str = "unknown",
    soil_desc: str = "unknown",
    sun_desc: str = "unknown",
    moist_desc: str = "unknown",
    elevation: float = 0.0,
    llm_endorsed: bool = False,
) -> tuple[float, dict]:
    """
    Hitung confidence score (0.0–1.0) dan breakdown untuk satu tanaman.

    Parameters
    ----------
    plant        : dict tanaman (dari JSON jurnal atau bali_plants)
    area_type    : tipe area saat ini ("pantai", "kota", "hutan", dll)
    soil_desc    : deskripsi tanah ("Tanah kering dan gundul", dll)
    sun_desc     : deskripsi cahaya
    moist_desc   : deskripsi kelembaban
    elevation    : ketinggian dalam meter
    llm_endorsed : True jika LLM memilih tanaman ini dari kandidat

    Returns
    -------
    (score_float, breakdown_dict)
    score_float  : 0.0–1.0
    breakdown    : dict berisi komponen-komponen score
    """
    # Ambil teks lingkungan tanaman dari beberapa field yang mungkin ada
    def _to_str(val) -> str:
        if isinstance(val, (list, tuple, set)):
            return " ".join(str(x) for x in val if x)
        return str(val) if val else ""

    plant_env = " ".join(filter(None, [
        _to_str(plant.get("lingkungan")),
        _to_str(plant.get("lingkungan_sesuai")),
        _to_str(plant.get("area")),   # bali_plants field (dapat berupa list[str])
        _to_str(plant.get("area_type")),
        _to_str(plant.get("manfaat")),
        _to_str(plant.get("penjelasan")),
        _to_str(plant.get("alasan")),
        _to_str(plant.get("kategori")),
        _to_str(plant.get("category")),
    ]))

    area_score      = _compute_area_score(plant_env, area_type)
    soil_score      = _compute_soil_score(plant_env, soil_desc)
    moisture_score  = _compute_moisture_score(plant_env, moist_desc)
    sunlight_score  = _compute_sunlight_score(plant_env, sun_desc)
    elevation_score = _compute_elevation_score(plant_env, elevation)
    llm_bonus       = 10.0 if llm_endorsed else 0.0

    raw_total = area_score + soil_score + moisture_score + sunlight_score + elevation_score + llm_bonus
    # Max possible = 40+15+15+10+10+10 = 100
    MAX_SCORE = 100.0

    confidence = round(min(raw_total / MAX_SCORE, 1.0), 4)

    breakdown = {
        "area_match":      round(area_score, 1),
        "soil_match":      round(soil_score, 1),
        "moisture_match":  round(moisture_score, 1),
        "sunlight_match":  round(sunlight_score, 1),
        "elevation_match": round(elevation_score, 1),
        "llm_bonus":       round(llm_bonus, 1),
        "raw_total":       round(raw_total, 1),
    }

    return confidence, breakdown


def rank_and_sort_plants(
    plants: list[dict],
    area_type: str = "unknown",
    soil_desc: str = "unknown",
    sun_desc: str = "unknown",
    moist_desc: str = "unknown",
    elevation: float = 0.0,
    endorsed_names: set[str] | None = None,
) -> list[dict]:
    """
    Hitung confidence score untuk semua tanaman, sort descending,
    dan tambahkan field rank (1 = terbaik, N = terakhir).

    Parameters
    ----------
    plants         : list tanaman (sudah merged dengan data LLM)
    endorsed_names : set nama tanaman yang LLM pilih (untuk bonus)

    Returns
    -------
    list tanaman yang sudah di-sort + field rank, confidence_score, confidence_pct, score_breakdown
    """
    if endorsed_names is None:
        endorsed_names = set()

    scored: list[tuple[float, dict]] = []
    for plant in plants:
        nama = (plant.get("nama") or "").lower().strip()
        endorsed = nama in {n.lower().strip() for n in endorsed_names}

        score, breakdown = compute_confidence(
            plant=plant,
            area_type=area_type,
            soil_desc=soil_desc,
            sun_desc=sun_desc,
            moist_desc=moist_desc,
            elevation=elevation,
            llm_endorsed=endorsed,
        )
        scored.append((score, plant, breakdown))

    # Sort descending by confidence
    scored.sort(key=lambda x: x[0], reverse=True)

    result: list[dict] = []
    for rank_num, (score, plant, breakdown) in enumerate(scored, start=1):
        pct_int = round(score * 100)
        updated = {
            **plant,
            "rank":             rank_num,
            "confidence_score": score,
            "confidence_pct":   f"{pct_int}%",
            "score_breakdown":  breakdown,
        }
        result.append(updated)

    return result


def confidence_label(pct: int) -> str:
    """Return label kecocokan berdasarkan persentase."""
    if pct >= 80:
        return "Sangat Cocok"
    if pct >= 65:
        return "Cocok"
    if pct >= 50:
        return "Cukup Cocok"
    return "Kurang Cocok"
