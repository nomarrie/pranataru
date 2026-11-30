import asyncio
from fastapi import APIRouter, Depends
from app.schemas.models import PredictRequest, PredictResponse
from app.services.orchestrator import orchestrate
from app.services.classifier import classify as clip_classify
from app.services.predictor import get_predictor
from app.services.karhutla_service import calculate_karhutla_risk
from pydantic import BaseModel, Field

router = APIRouter()


class KarhutlaPredictRequest(BaseModel):
    pm25: float = Field(..., description="Partikulat PM2.5 dalam µg/m³")
    lst: float = Field(..., description="Suhu permukaan (LST) dalam °C")
    ndvi: float = Field(..., description="Indeks vegetasi NDVI (-1 s/d 1)")
    water_occurrence: float = Field(0.0, description="Persentase kemunculan air (0-100%)")
    area_type: str = Field("unknown", description="Tipe area: hutan, lahan_kosong, desa, kota, dll")
    slope: float = Field(0.0, description="Kemiringan lereng dalam derajat")


@router.post("/predict", response_model=PredictResponse)
async def predict(request: PredictRequest):
    rf = get_predictor()

    # Optional: classify image (offload CPU-bound inference to thread pool)
    clip_result = None
    if request.image_base64:
        clip_result = await asyncio.to_thread(clip_classify, request.image_base64)

    data = await orchestrate(request, rf, clip_result)
    return PredictResponse(success=True, data=data)


@router.post("/predict/karhutla")
async def predict_karhutla(request: KarhutlaPredictRequest):
    """
    Prediksi indeks risiko kebakaran hutan/lahan dan bahaya kabut asap biomassa.
    """
    result = calculate_karhutla_risk(
        pm25=request.pm25,
        lst=request.lst,
        ndvi=request.ndvi,
        water_occ=request.water_occurrence,
        area_type=request.area_type,
        slope=request.slope,
    )
    return {"success": True, "data": result}
