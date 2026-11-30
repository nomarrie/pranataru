import asyncio
from fastapi import APIRouter
from app.schemas.models import ClassifyImageRequest, ClassifyImageResponse, ClassifyImageResponseData
from app.services.classifier import classify

router = APIRouter()


@router.post("/classify-image", response_model=ClassifyImageResponse)
async def classify_image(request: ClassifyImageRequest):
    result = await asyncio.to_thread(classify, request.image_base64)
    return ClassifyImageResponse(
        success=True,
        data=ClassifyImageResponseData(
            area_type=result["area_type"],
            confidence=result["confidence"],
            reasoning=result.get("reasoning", ""),
            soil=result.get("soil", "unknown"),
            sunlight=result.get("sunlight", "unknown"),
            moisture=result.get("moisture", "unknown"),
            ground=result.get("ground", "unknown"),
            source=result.get("source", "heuristic"),
            all_scores=result.get("all_scores", {}),
        ),
    )
