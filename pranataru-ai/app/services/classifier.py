"""
Image classifier — CLIP zero-shot with enhanced scene analysis.

Detects:
- Area type (urban, forest, beach, etc.) — from existing 7 categories
- Soil condition (dry/barren, fertile, rocky, sandy, clay) — NEW
- Sunlight level (full sun, partial shade, full shade) — NEW
- Moisture (dry, moderate, wet) — NEW
- Ground type (paved, soil, grass, sand, gravel) — NEW
"""

import base64
import io
import json
import re
import numpy as np
import httpx
from PIL import Image
from app.config import settings

# ── Stage-1 scene validity gate (outdoor land/environment vs non-land objects) ──
VALID_LAND_CATEGORIES = [
    "outdoor land, soil, yard, garden, park, or natural landscape",
    "outdoor street, city buildings, sidewalk, or urban neighborhood",
    "outdoor beach, coastline, forest, mountain, field, or rural village",
    "outdoor plants, trees, grass, or greenery on the ground",
    "bare soil, dirt ground, gravel, sand, or paved outdoor ground",
]

INVALID_NON_LAND_CATEGORIES = {
    "laptop, computer monitor, keyboard, smartphone, or electronic device": (
        "Foto terdeteksi sebagai perangkat elektronik/layar, bukan foto lahan. "
        "Harap unggah foto area luar ruangan, tanah, pekarangan, taman, atau jalan yang ingin dianalisis."
    ),
    "indoor room, desk, office, bedroom, wall, or furniture interior": (
        "Foto terdeteksi sebagai area dalam ruangan/meja, bukan foto lahan. "
        "Harap unggah foto lahan atau lingkungan luar ruangan."
    ),
    "human face, selfie, portrait, or people indoors": (
        "Foto terdeteksi sebagai wajah/orang, bukan foto lahan. "
        "Harap unggah foto lahan atau area luar ruangan."
    ),
    "screenshot, document, text on screen, chart, diagram, or UI interface": (
        "Foto terdeteksi sebagai tangkapan layar/dokumen, bukan foto lahan nyata. "
        "Harap unggah foto langsung area lahan luar ruangan."
    ),
    "food, drink, household object, vehicle interior, or product closeup": (
        "Foto terdeteksi sebagai objek biasa, bukan foto lahan. "
        "Harap unggah foto lahan, tanah, pekarangan, atau area luar ruangan."
    ),
}

LAND_VALIDITY_CATEGORIES = VALID_LAND_CATEGORIES + list(INVALID_NON_LAND_CATEGORIES.keys())

# ── Existing area type categories ──
AREA_CATEGORIES = [
    "urban area with buildings",
    "beach coastline",
    "village rural area",
    "forest jungle",
    "industrial area",
    "park garden",
]

# ── NEW: condition detection prompts ──
SOIL_CATEGORIES = [
    "dry barren soil with no vegetation",
    "fertile dark soil with rich organic matter",
    "rocky soil with stones and pebbles",
    "sandy soil like beach sand",
    "clay soil that is sticky when wet",
    "red laterite soil common in tropics",
    "compacted soil from foot traffic",
]

SUNLIGHT_CATEGORIES = [
    "direct bright sunlight shining on ground",
    "partial shade with dappled sunlight through trees",
    "full shade with no direct sunlight, dark area",
    "overcast cloudy lighting conditions",
]

MOISTURE_CATEGORIES = [
    "dry dusty environment with no water",
    "moderate moisture, normal soil moisture",
    "wet damp environment, water visible or recent rain",
    "irrigated garden soil, clearly watered regularly",
]

GROUND_CATEGORIES = [
    "paved concrete or asphalt surface",
    "bare soil or dirt ground",
    "grass lawn or grassy area",
    "sand surface",
    "gravel or pebble surface",
    "tile or brick paved surface",
    "mulch or wood chip covered area",
]

CATEGORY_MAPS = {
    "area": AREA_CATEGORIES,
    "soil": SOIL_CATEGORIES,
    "sunlight": SUNLIGHT_CATEGORIES,
    "moisture": MOISTURE_CATEGORIES,
    "ground": GROUND_CATEGORIES,
}

_g_zero_shot_classifier = None
_g_zero_shot_device = "cpu"
_load_error = ""
AREA_TYPES = {"kota", "pantai", "desa", "hutan", "unknown"}


def _resolve_hf_device():
    """Return a transformers pipeline device id. -1 means CPU."""
    if settings.vision_device.lower() == "cpu":
        return -1, "cpu"
    if settings.vision_device.lower().startswith("cuda"):
        try:
            import torch
            if torch.cuda.is_available():
                return 0, "cuda"
        except Exception:
            return -1, "cpu"
    try:
        import torch
        if torch.cuda.is_available():
            return 0, "cuda"
    except Exception:
        pass
    return -1, "cpu"


def _load_zero_shot_classifier():
    global _g_zero_shot_classifier, _g_zero_shot_device, _load_error
    if _g_zero_shot_classifier is not None:
        return _g_zero_shot_classifier, True

    try:
        from transformers import pipeline

        device_id, device_label = _resolve_hf_device()
        try:
            classifier = pipeline(
                task="zero-shot-image-classification",
                model=settings.vision_model,
                device=device_id,
                local_files_only=True,
            )
        except Exception:
            classifier = pipeline(
                task="zero-shot-image-classification",
                model=settings.vision_model,
                device=device_id,
            )
        _g_zero_shot_classifier = classifier
        _g_zero_shot_device = device_label
        _load_error = ""
        return _g_zero_shot_classifier, True
    except Exception as e:
        _load_error = str(e)
        return None, False


_g_resnet_model = None

def _load_resnet_classifier():
    global _g_resnet_model, _load_error, _g_zero_shot_device
    if _g_resnet_model is not None:
        return _g_resnet_model, True
        
    try:
        import os
        import torch
        from torchvision.models import resnet50
        
        device = "cuda" if torch.cuda.is_available() else "cpu"
        _g_zero_shot_device = device
        
        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        model_path = os.path.join(base_dir, "resnet-no-pretrained.pth")
        if not os.path.isfile(model_path):
            _load_error = f"ResNet50 checkpoint not found at {model_path}"
            return None, False

        model = resnet50(num_classes=5)
        state_dict = torch.load(model_path, map_location=device, weights_only=True)
        model.load_state_dict(state_dict)
        model.to(device)
        model.eval()
        
        _g_resnet_model = model
        _load_error = ""
        return _g_resnet_model, True
    except Exception as e:
        _load_error = str(e)
        return None, False


def _zero_shot_classify(image: Image.Image, categories: list[str], classifier):
    """Run Hugging Face zero-shot image classification for a set of categories."""
    predictions = classifier(image, candidate_labels=categories)
    return {
        item["label"]: float(item["score"])
        for item in predictions
        if item.get("label") in categories
    }


def _heuristic_classify(pixels: np.ndarray, categories_key: str) -> dict:
    """Heuristic fallback using average RGB analysis."""
    h, w, _ = pixels.shape
    avg_r = pixels[:, :, 0].mean()
    avg_g = pixels[:, :, 1].mean()
    avg_b = pixels[:, :, 2].mean()

    if categories_key == "area":
        if avg_g > 140 and avg_g > avg_r + 20:
            return {"forest jungle": 0.6, "park garden": 0.3, "village rural area": 0.1}
        if avg_b > 140 and avg_b > avg_r + 30 and avg_b > avg_g:
            return {"beach coastline": 0.7, "village rural area": 0.2, "urban area with buildings": 0.1}
        if avg_r > avg_g and avg_r > avg_b:
            return {"urban area with buildings": 0.5, "industrial area": 0.3, "beach coastline": 0.2}
        return {"village rural area": 0.4, "park garden": 0.3, "urban area with buildings": 0.3}

    if categories_key == "soil":
        brightness = (avg_r + avg_g + avg_b) / 3
        if brightness > 180 and avg_g < 130:
            return {"sandy soil like beach sand": 0.5, "dry barren soil with no vegetation": 0.3, "rocky soil with stones and pebbles": 0.2}
        if avg_g > avg_r + 20:
            return {"fertile dark soil with rich organic matter": 0.5, "moderate moisture, normal soil moisture": 0.3, "grass lawn or grassy area": 0.2}
        if brightness < 80:
            return {"fertile dark soil with rich organic matter": 0.4, "clay soil that is sticky when wet": 0.3, "compacted soil from foot traffic": 0.3}
        return {"compacted soil from foot traffic": 0.3, "moderate moisture, normal soil moisture": 0.5, "clay soil that is sticky when wet": 0.2}

    if categories_key == "sunlight":
        brightness = (avg_r + avg_g + avg_b) / 3
        if brightness > 180:
            return {"direct bright sunlight shining on ground": 0.6, "partial shade with dappled sunlight through trees": 0.3, "overcast cloudy lighting conditions": 0.1}
        if brightness > 100:
            return {"partial shade with dappled sunlight through trees": 0.5, "overcast cloudy lighting conditions": 0.3, "direct bright sunlight shining on ground": 0.2}
        return {"full shade with no direct sunlight, dark area": 0.6, "overcast cloudy lighting conditions": 0.3, "partial shade with dappled sunlight through trees": 0.1}

    if categories_key == "moisture":
        brightness = (avg_r + avg_g + avg_b) / 3
        if avg_g > avg_r + 30 and avg_g > avg_b:
            return {"irrigated garden soil, clearly watered regularly": 0.4, "moderate moisture, normal soil moisture": 0.3, "wet damp environment, water visible or recent rain": 0.3}
        if brightness > 180:
            return {"dry dusty environment with no water": 0.5, "moderate moisture, normal soil moisture": 0.3, "sandy soil like beach sand": 0.2}
        return {"moderate moisture, normal soil moisture": 0.5, "dry dusty environment with no water": 0.3, "irrigated garden soil, clearly watered regularly": 0.2}

    return {}


def _extract_json(text: str) -> dict | None:
    """Extract a JSON object from a model response."""
    try:
        return json.loads(text)
    except Exception:
        pass
    match = re.search(r"\{.*\}", text or "", re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group())
    except Exception:
        return None


def _qwen_vl_classify(image_base64: str) -> dict | None:
    """Classify a photo through a local Ollama-compatible vision model."""
    prompt = """Analisis foto lingkungan untuk PranaTaru.
Kembalikan JSON valid saja tanpa markdown:
{
  "area_type": "kota|pantai|desa|hutan|unknown",
  "confidence": 0.0,
  "reasoning": "alasan singkat dalam bahasa Indonesia",
  "soil": "unknown atau kondisi tanah",
  "sunlight": "unknown atau kondisi cahaya",
  "moisture": "unknown atau kelembaban",
  "ground": "unknown atau tipe permukaan"
}
Jangan invent kategori area di luar pilihan area_type."""

    try:
        with httpx.Client(timeout=settings.vision_timeout_seconds) as client:
            resp = client.post(
                settings.vision_api_url,
                json={
                    "model": settings.vision_model,
                    "stream": False,
                    "messages": [
                        {
                            "role": "user",
                            "content": prompt,
                            "images": [image_base64],
                        }
                    ],
                    "format": "json",
                },
            )
        if resp.status_code != 200:
            return None
        payload = resp.json()
        content = payload.get("message", {}).get("content") or payload.get("response", "")
        parsed = _extract_json(content)
        if not parsed:
            return None

        area_type = str(parsed.get("area_type", "unknown")).lower()
        if area_type not in AREA_TYPES:
            area_type = "unknown"
        confidence = float(parsed.get("confidence", 0) or 0)
        confidence = max(0.0, min(1.0, confidence))
        return {
            "area_type": area_type,
            "confidence": round(confidence, 4),
            "reasoning": str(parsed.get("reasoning", "")),
            "soil": str(parsed.get("soil", "unknown") or "unknown"),
            "sunlight": str(parsed.get("sunlight", "unknown") or "unknown"),
            "moisture": str(parsed.get("moisture", "unknown") or "unknown"),
            "ground": str(parsed.get("ground", "unknown") or "unknown"),
            "all_scores": {},
            "detailed_scores": {},
            "source": "qwen-vl",
        }
    except Exception as e:
        print(f"[VLM] Error: {e}")
        return None


def _resnet_classify(image_base64: str) -> dict:
    try:
        import torch
        import torchvision.transforms as T
        import torch.nn.functional as F
        
        image_data = base64.b64decode(image_base64)
        image = Image.open(io.BytesIO(image_data)).convert("RGB")
        
        transform = T.Compose([
            T.Resize((224, 224)),
            T.ToTensor(),
            T.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
        ])
        
        img_tensor = transform(image).unsqueeze(0).to(_g_zero_shot_device)
        
        with torch.no_grad():
            outputs = _g_resnet_model(img_tensor)
            probs = F.softmax(outputs, dim=1)[0]
            
        conf, pred_idx = torch.max(probs, dim=0)
        
        classes = ["desa", "hutan", "kota", "pantai", "unknown"]
        area_type = classes[pred_idx.item()]
        is_valid_land = area_type != "unknown"
        
        return {
            "area_type": area_type,
            "confidence": round(conf.item(), 4),
            "is_valid_land": is_valid_land,
            "land_confidence": round(conf.item(), 4) if is_valid_land else round(1.0 - conf.item(), 4),
            "rejection_reason": None if is_valid_land else (
                "Foto tidak terdeteksi sebagai lahan atau area luar ruangan. "
                "Harap unggah foto lahan, taman, jalan, pantai, atau hutan yang valid."
            ),
            "reasoning": "Klasifikasi menggunakan ResNet50 lokal.",
            "soil": "unknown",
            "soil_confidence": 0.0,
            "sunlight": "unknown",
            "moisture": "unknown",
            "ground": "unknown",
            "source": "resnet",
            "detailed_scores": {},
            "all_scores": {classes[i]: round(probs[i].item(), 4) for i in range(5)}
        }
    except Exception as e:
        return {"area_type": "unknown", "confidence": 0, "error": str(e), "source": "heuristic"}


# ── Public API ──

AVAILABLE = False
_model = None
_provider_source = "heuristic"


def init():
    global AVAILABLE, _model, _provider_source
    if settings.vision_provider == "heuristic":
        print("[Vision] Using heuristic classifier")
        AVAILABLE = False
        _provider_source = "heuristic"
        return
    if settings.vision_provider == "qwen_vl":
        print(f"[Vision] Using local VLM lazily: {settings.vision_model}")
        AVAILABLE = False
        _provider_source = "qwen-vl"
        return
    if settings.vision_provider == "resnet":
        _model, ok = _load_resnet_classifier()
        if ok:
            AVAILABLE = True
            _provider_source = "resnet"
            print(f"[Vision] ResNet loaded on {_g_zero_shot_device}: resnet-no-pretrained.pth")
        else:
            AVAILABLE = False
            _provider_source = "heuristic"
            print(f"[Vision] ResNet unavailable, using heuristic fallback: {_load_error}")
        return
    if settings.vision_provider not in {"clip", "siglip"}:
        print(f"[Vision] Unknown provider '{settings.vision_provider}', using heuristic fallback")
        AVAILABLE = False
        _provider_source = "heuristic"
        return
    try:
        _model, ok = _load_zero_shot_classifier()
        if ok:
            AVAILABLE = True
            _provider_source = settings.vision_provider
            print(f"[Vision] {settings.vision_provider} loaded on {_g_zero_shot_device}: {settings.vision_model}")
        else:
            AVAILABLE = False
            _provider_source = "heuristic"
            print(f"[Vision] {settings.vision_provider} unavailable, using heuristic fallback: {_load_error}")
    except Exception as e:
        AVAILABLE = False
        _provider_source = "heuristic"
        print(f"[Vision] unavailable, using heuristic fallback: {e}")


def classify(image_base64: str) -> dict:
    """
    Analyze a single image. Returns:
    {
        "area_type": str,
        "confidence": float,
        "all_scores": {...},
        "soil": str,
        "soil_confidence": float,
        "sunlight": str,
        "moisture": str,
        "ground": str,
    }
    """
    if settings.vision_provider == "resnet":
        if AVAILABLE and _model:
            return _resnet_classify(image_base64)
            
    if settings.vision_provider == "qwen_vl":
        vlm_result = _qwen_vl_classify(image_base64)
        if vlm_result:
            return vlm_result

    # Decode image
    try:
        image_data = base64.b64decode(image_base64)
        image = Image.open(io.BytesIO(image_data)).convert("RGB")
    except Exception as e:
        return {"area_type": "unknown", "confidence": 0, "error": str(e), "source": "heuristic"}

    pixels = np.array(image)
    result = {}
    land_confidence = 1.0

    if AVAILABLE and _model:
        # Stage 1: Validate that the photo depicts outdoor land/environment,
        # not a laptop, screen, indoor furniture, selfie, or unrelated object.
        try:
            validity_scores = _zero_shot_classify(image, LAND_VALIDITY_CATEGORIES, _model)
            if validity_scores:
                valid_score = sum(validity_scores.get(c, 0.0) for c in VALID_LAND_CATEGORIES)
                invalid_scores = {c: validity_scores.get(c, 0.0) for c in INVALID_NON_LAND_CATEGORIES}
                top_invalid = max(invalid_scores, key=invalid_scores.get)
                top_overall = max(validity_scores, key=validity_scores.get)
                land_confidence = valid_score
                is_valid_land = (
                    valid_score >= 0.50
                    and not (top_overall in INVALID_NON_LAND_CATEGORIES and valid_score < 0.60)
                )
                if not is_valid_land:
                    reason = INVALID_NON_LAND_CATEGORIES[top_invalid]
                    return {
                        "area_type": "unknown",
                        "confidence": 0.0,
                        "is_valid_land": False,
                        "land_confidence": round(valid_score, 4),
                        "rejection_reason": reason,
                        "detected_non_land": top_invalid,
                        "reasoning": reason,
                        "all_scores": {k: round(v, 4) for k, v in validity_scores.items()},
                        "soil": "unknown",
                        "soil_confidence": 0.0,
                        "sunlight": "unknown",
                        "moisture": "unknown",
                        "ground": "unknown",
                        "source": _provider_source,
                        "detailed_scores": {},
                    }
        except Exception as e:
            print(f"[Vision] Land validity check failed, continuing: {e}")

        for key in ["area", "soil", "sunlight", "moisture", "ground"]:
            try:
                scores = _zero_shot_classify(image, CATEGORY_MAPS[key], _model)
                result[key] = scores
            except Exception as e:
                result[key] = _heuristic_classify(pixels, key)
    else:
        for key in ["area", "soil", "sunlight", "moisture", "ground"]:
            result[key] = _heuristic_classify(pixels, key)

    # Build area_type from area scores
    area_scores = result.get("area", {})
    AREA_MAP = {
        "urban area with buildings": "kota",
        "industrial area": "kota",
        "beach coastline": "pantai",
        "village rural area": "desa",
        "park garden": "desa",
        "forest jungle": "hutan",
    }
    mapped = {}
    for cat, score in area_scores.items():
        mapped_type = AREA_MAP.get(cat, "unknown")
        mapped[mapped_type] = mapped.get(mapped_type, 0) + score

    best_area = max(mapped, key=mapped.get) if mapped else "unknown"
    best_conf = mapped.get(best_area, 0)

    # Get top condition names
    def best_name(scores_dict):
        if not scores_dict:
            return "unknown"
        return max(scores_dict, key=scores_dict.get)

    def best_conf_val(scores_dict):
        if not scores_dict:
            return 0
        return scores_dict[max(scores_dict, key=scores_dict.get)]

    return {
        "area_type": best_area,
        "confidence": round(best_conf, 4),
        "is_valid_land": True,
        "land_confidence": round(land_confidence, 4),
        "rejection_reason": None,
        "reasoning": f"Klasifikasi zero-shot berbasis {_provider_source.upper()} lokal." if AVAILABLE and _model else "Klasifikasi fallback berbasis warna dominan foto.",
        "all_scores": {k: round(v, 4) for k, v in area_scores.items()},
        "soil": best_name(result.get("soil", {})),
        "soil_confidence": round(best_conf_val(result.get("soil", {})), 4),
        "sunlight": best_name(result.get("sunlight", {})),
        "moisture": best_name(result.get("moisture", {})),
        "ground": best_name(result.get("ground", {})),
        "source": _provider_source if AVAILABLE and _model else "heuristic",
        "detailed_scores": {
            "soil": {k: round(v, 4) for k, v in result.get("soil", {}).items()},
            "sunlight": {k: round(v, 4) for k, v in result.get("sunlight", {}).items()},
            "moisture": {k: round(v, 4) for k, v in result.get("moisture", {}).items()},
            "ground": {k: round(v, 4) for k, v in result.get("ground", {}).items()},
        },
    }


def get_status() -> dict:
    if settings.vision_provider == "resnet":
        loaded = _g_resnet_model is not None
        return {
            "provider": "resnet",
            "source": "resnet" if loaded else "heuristic",
            "loaded": loaded,
            "model": "resnet-no-pretrained.pth",
            "type": "ResNet50 local image classifier",
            "device": _g_zero_shot_device if loaded else "unknown",
            "error": _load_error or None,
        }
    if settings.vision_provider == "qwen_vl":
        return {
            "provider": "qwen_vl",
            "source": "qwen-vl",
            "loaded": True,
            "model": settings.vision_model,
            "type": "Ollama-compatible vision language model (lazy)",
        }
    if AVAILABLE:
        return {
            "provider": settings.vision_provider,
            "source": _provider_source,
            "loaded": True,
            "model": settings.vision_model,
            "type": f"{settings.vision_provider.upper()} zero-shot image classifier",
            "device": _g_zero_shot_device,
        }
    return {
        "provider": settings.vision_provider if settings.vision_provider in {"clip", "siglip"} else "heuristic",
        "source": "heuristic",
        "loaded": True,
        "model": "rgb-heuristic",
        "type": "heuristic fallback",
        "fallback_reason": _load_error,
    }
