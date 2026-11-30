import time
from fastapi import APIRouter
from app.schemas.models import HealthResponse, ModelStatus
from app.config import settings
from app.services.predictor import get_predictor
from app.services.classifier import get_status as get_classifier_status
from app.services.gee_service import get_gee_status

router = APIRouter()
start_time = time.time()


@router.get("/health", response_model=HealthResponse)
async def health():
    rf = get_predictor()
    rf_metrics = rf.get_metrics()
    vision = get_classifier_status()
    llm_provider = settings.llm_provider.lower()
    gee_available, gee_error = get_gee_status()

    return HealthResponse(
        status="ok",
        models={
            "green_scorer": ModelStatus(
                loaded=rf.is_loaded,
                version=rf_metrics.get("model_type", "unknown"),
                type=rf_metrics.get("model_type", "TabularRegressor"),
            ),
            "image_classifier": ModelStatus(
                loaded=bool(vision.get("loaded")),
                version=vision.get("model", "unknown"),
                type=vision.get("type", "unknown"),
            ),
            "llm": ModelStatus(
                loaded=llm_provider in ("llama_cpp", "openai_compat", "vllm", "lmstudio", "ollama", "template") or bool(settings.llm_api_key),
                version=settings.llm_model,
                type=llm_provider,
            ),
        },
        ai_runtime={
            "llm_provider": llm_provider,
            "llm_model": settings.llm_model,
            "vision_provider": vision.get("provider"),
            "vision_source": vision.get("source"),
            "vision_model": vision.get("model"),
            "gee_available": gee_available,
            "gee_source": "live_gee" if gee_available else "cached_demo_fallback",
            "gee_error": gee_error,
            "fallback_enabled": True,
        },
        uptime_seconds=round(time.time() - start_time),
    )
