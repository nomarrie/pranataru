# pyrefly: ignore [missing-import]
from fastapi import APIRouter
from app.schemas.models import ModelInfoResponse
from app.services.predictor import get_predictor

router = APIRouter()


@router.get("/model/info", response_model=ModelInfoResponse)
async def model_info():
    rf = get_predictor()
    metrics = rf.get_metrics()
    return ModelInfoResponse(**metrics)
