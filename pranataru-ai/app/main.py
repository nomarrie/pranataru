"""
PranaTaru — Scoring & Classification Server

3 models in 1 FastAPI app:
- Tabular scorer: Green Priority Score (champion model/fallback RF)
- CLIP: Image classification (zero-shot)
- LLM: Orchestrator (generate final output)

BE Node.js calls /predict → AI does scorer+vision+LLM internally.
"""

from contextlib import asynccontextmanager
import time
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.router import include_api_routes
from app.services.predictor import get_predictor
from app.services.bootstrap import ensure_local_artifacts
from app.services.classifier import init as init_classifier, get_status as get_classifier_status
from app.services.gee_service import get_gee_status, initialize_gee
from app.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"\n{'='*50}")
    print(f"PranaTaru Server starting...")
    print(f"  Mode: {settings.deployment_mode}")
    ensure_local_artifacts()
    init_classifier()
    initialize_gee()
    scorer = get_predictor()
    print(f"  Scoring model loaded: {scorer.is_loaded}")
    if scorer.is_loaded:
        metrics = scorer.get_metrics()
        print(f"  Scorer type: {metrics.get('model_type', '?')}")
        print(f"  Scorer R²: {metrics.get('metrics', {}).get('r2', '?')}")
        print(f"  Scorer Features: {len(metrics.get('features', []))}")
    llm_ready = bool(settings.llm_api_key) or settings.llm_provider in ("llama_cpp", "ollama", "lmstudio", "vllm")
    print(f"  LLM configured: {llm_ready} ({settings.llm_provider})")
    vision = get_classifier_status()
    gee_available, gee_error = get_gee_status()
    print(f"  Vision provider: {vision.get('source')} ({vision.get('model')})")
    print(f"  GEE: {'live' if gee_available else 'fallback'}{f' ({gee_error})' if gee_error else ''}")
    print(f"{'='*50}\n")
    yield
    print("Server shutting down.")


app = FastAPI(
    title="PranaTaru Scorer",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

include_api_routes(app)
