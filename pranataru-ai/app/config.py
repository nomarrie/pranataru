# pyrefly: ignore [missing-import]
from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = {"env_prefix": "AI_", "env_file": PROJECT_ROOT / ".env", "extra": "ignore"}

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "INFO"

    # Model
    model_path: str = str(Path(__file__).parent / "models" / "model.pkl")
    auto_setup: bool = True
    bootstrap_training_samples: int = 5_000
    bootstrap_rf_estimators: int = 60
    bootstrap_rf_max_depth: int = 12

    # LLM / local orchestrator
    llm_provider: str = "llama_cpp"  # llama_cpp | openai_compat | vllm | lmstudio | ollama | anthropic | template
    llm_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("AI_LLM_API_KEY", "LLM_API_KEY"),
    )
    llm_api_url: str = Field(
        default="http://localhost:8080/v1/chat/completions",
        validation_alias=AliasChoices("AI_LLM_API_URL", "LLM_API_URL"),
    )
    llm_model: str = Field(
        default="qwen3.5-9b-q4_k_m",
        validation_alias=AliasChoices("AI_LLM_MODEL", "LLM_MODEL"),
    )
    llm_timeout_seconds: float = 300.0

    # Vision / photo classifier
    vision_provider: str = "resnet"  # resnet | qwen_vl | clip | siglip | heuristic
    vision_api_url: str = "http://localhost:11434/api/chat"
    vision_model: str = "openai/clip-vit-base-patch32"
    vision_device: str = "auto"
    vision_timeout_seconds: float = 30.0
    
    # GEE
    gee_project: str = ""
    google_application_credentials: str = Field(
        default="./service-account.json",
        validation_alias="GOOGLE_APPLICATION_CREDENTIALS",
    )

    # External public data providers
    nasa_power_base_url: str = Field(
        default="https://power.larc.nasa.gov/api/temporal/daily/point",
        validation_alias=AliasChoices("AI_NASA_POWER_BASE_URL", "NASA_POWER_BASE_URL"),
    )
    openaq_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("AI_OPENAQ_API_KEY", "OPENAQ_API_KEY"),
    )
    openaq_base_url: str = Field(
        default="https://api.openaq.org/v3",
        validation_alias=AliasChoices("AI_OPENAQ_BASE_URL", "OPENAQ_BASE_URL"),
    )
    open_meteo_air_quality_url: str = Field(
        default="https://air-quality-api.open-meteo.com/v1/air-quality",
        validation_alias=AliasChoices("AI_OPEN_METEO_AIR_QUALITY_URL", "OPEN_METEO_AIR_QUALITY_URL"),
    )
    gbif_base_url: str = Field(
        default="https://api.gbif.org/v1",
        validation_alias=AliasChoices("AI_GBIF_BASE_URL", "GBIF_BASE_URL"),
    )
    external_data_timeout_seconds: float = Field(
        default=20.0,
        validation_alias=AliasChoices("AI_EXTERNAL_DATA_TIMEOUT_SECONDS", "EXTERNAL_DATA_TIMEOUT_SECONDS"),
    )

    # Deployment mode: local | llama_cpp | ollama | huggingface
    deployment_mode: str = "local"

settings = Settings()
