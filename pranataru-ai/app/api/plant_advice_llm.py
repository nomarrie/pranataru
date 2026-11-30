from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from app.services.plant_advisor import get_llm_saran

router = APIRouter()

class PlantAdviceLlmRequest(BaseModel):
    area_type: str
    soil_desc: str
    sun_desc: str
    moist_desc: str
    top_plants: List[dict] = []   # kept for API compat; ignored (LLM uses journal now)
    elevation: float = 0.0        # elevasi lokasi dalam meter (opsional)


@router.post("/plant-advice-llm")
async def plant_advice_llm(req: PlantAdviceLlmRequest):
    try:
        llm_result = await get_llm_saran(
            req.area_type,
            req.soil_desc,
            req.sun_desc,
            req.moist_desc,
            req.top_plants,
            elevation=req.elevation,
        )
        if not llm_result:
            raise HTTPException(status_code=500, detail="LLM tidak menghasilkan output. Coba lagi.")

        saran_umum = llm_result.get("saran_umum", "")
        recommendations = llm_result.get("recommendations", [])
        journal_sources = llm_result.get("sources", [])

        if not saran_umum and not recommendations:
            raise HTTPException(status_code=500, detail="LLM tidak menghasilkan output yang valid.")

        return {
            "success": True,
            "data": {
                "saran_umum": saran_umum,
                "recommendations": recommendations,   # sudah terurut rank 1..N dengan confidence_pct
                "journal_sources": journal_sources,
                "total_recommendations": len(recommendations),
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

