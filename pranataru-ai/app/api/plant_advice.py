"""
Plant Advice endpoint.

POST /api/v1/plant-advice
Body: { image_base64: string, lat?: float, lon?: float }

1. Classify image via CLIP (area, soil, sunlight, moisture, ground)
2. Match against Bali plant database
3. Return top plant recommendations
"""

import asyncio
from fastapi import APIRouter, HTTPException, Body
from typing import Optional
from app.services.classifier import classify
from app.services.plant_advisor import get_advice
from app.services.area_classifier import classify_area_type
from app.schemas.models import Recommendation

router = APIRouter()


@router.post("/plant-advice")
async def plant_advice(
    image_base64: str = Body(...),
    lat: Optional[float] = Body(None),
    lon: Optional[float] = Body(None),
):
    if not image_base64:
        raise HTTPException(status_code=400, detail="image_base64 required")

    # 1. CLIP analyze the photo (offload CPU-bound inference to thread pool)
    clip_result = await asyncio.to_thread(classify, image_base64)

    # 1b. Reject non-land / indoor / electronic / unrelated photos BEFORE GPS fallback
    if clip_result.get("is_valid_land") is False:
        reason = clip_result.get("rejection_reason") or (
            "Foto tidak terdeteksi sebagai lahan atau area luar ruangan. "
            "Harap unggah foto lahan, tanah, taman, jalan, pantai, atau hutan yang valid."
        )
        raise HTTPException(status_code=422, detail=reason)

    # 2. If GPS provided, enhance area type
    if lat is not None and lon is not None:
        gps_area = await asyncio.to_thread(classify_area_type, lat, lon)
        # Only override if CLIP is unsure (confidence < 0.5)
        if clip_result.get("confidence", 0) < 0.5:
            clip_result["area_type"] = gps_area
            clip_result["confidence"] = 0.5

    # 3. Get plant advice (fast path, no LLM)
    advice = await get_advice(clip_result, lat, lon, skip_llm=True)

    return {
        "success": True,
        "data": advice,
    }
