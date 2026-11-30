from pydantic import BaseModel, Field
from typing import Optional


# ── Predict Request ──

class PlantCandidate(BaseModel):
    nama: str
    namaLatin: str = ""
    co2KgPerTahun: float = 0
    alasan: str = ""


class PredictRequest(BaseModel):
    location_id: str
    features: dict[str, float]
    image_base64: Optional[str] = None
    plant_candidates: list[PlantCandidate] = Field(default_factory=list)
    external_context: dict = Field(default_factory=dict)
    skip_llm: bool = False


# ── Predict Response ──

class Recommendation(BaseModel):
    nama: str
    namaLatin: str = ""
    alasan: str = ""
    co2KgPerTahun: float = 0.0
    # Ranking & Confidence (additive, backward-compatible)
    rank: Optional[int] = None               # 1 = terbaik, N = terakhir
    confidence_score: Optional[float] = None  # 0.0–1.0
    confidence_pct: Optional[str] = None     # e.g. "87%"
    score_breakdown: Optional[dict] = None   # detail komponen scoring
    # Extra fields from journal recommendations
    image_url: Optional[str] = None
    jurnal: Optional[str] = None
    pdf: Optional[str] = None
    lingkungan_sesuai: Optional[str] = None


class Co2Estimation(BaseModel):
    total_per_year: float
    methodology: str = ""


class PredictResponseData(BaseModel):
    score: float
    status: str
    reasoning: str
    recommendations: list[Recommendation] = Field(default_factory=list)
    co2_estimation: Optional[Co2Estimation] = None
    saran_aksi: str = ""
    feature_importance: dict[str, float] = Field(default_factory=dict)
    model_version: str = "tabular-v1.0"
    area_type: Optional[str] = None
    area_confidence: Optional[float] = None
    llm_used: bool = False
    score_source: str = "scorer+template"
    vision_source: Optional[str] = None
    vision_reasoning: Optional[str] = None
    computed_at: str = ""


class PredictResponse(BaseModel):
    success: bool = True
    data: PredictResponseData


# ── Health ──

class ModelStatus(BaseModel):
    loaded: bool
    version: str = ""
    type: str = ""


class HealthResponse(BaseModel):
    status: str = "ok"
    models: dict[str, ModelStatus] = Field(default_factory=dict)
    uptime_seconds: float = 0
    ai_runtime: dict = Field(default_factory=dict)


# ── Model Info ──

class ModelInfoResponse(BaseModel):
    model_type: str = ""
    profile: str = ""
    features: list[str] = Field(default_factory=list)
    n_estimators: int = 0
    metrics: dict = Field(default_factory=dict)
    feature_importance: dict[str, float] = Field(default_factory=dict)
    trained_at: str = ""
    data_sources: list[str] = Field(default_factory=list)
    champion_selection: dict = Field(default_factory=dict)
    leaderboard: list[dict] = Field(default_factory=list)


# ── Classify Image ──

class ClassifyImageRequest(BaseModel):
    image_base64: str
    filename: str = ""


class ClassifyImageResponseData(BaseModel):
    area_type: str
    confidence: float
    reasoning: str = ""
    soil: str = "unknown"
    sunlight: str = "unknown"
    moisture: str = "unknown"
    ground: str = "unknown"
    source: str = "heuristic"
    all_scores: dict[str, float] = Field(default_factory=dict)


class ClassifyImageResponse(BaseModel):
    success: bool = True
    data: ClassifyImageResponseData
