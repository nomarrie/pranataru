from app.api.predict import router as predict_router
from app.api.health import router as health_router
from app.api.model_info import router as model_info_router
from app.api.classify import router as classify_router
from app.api.assess import router as assess_router
from app.api.plant_advice import router as plant_advice_router
from app.api.plant_advice_llm import router as plant_advice_llm_router
from app.api.gee import router as gee_router
from app.api.external_data import router as external_data_router
from app.api.chatbot import router as chatbot_router

API_PREFIX = "/api/v1"

API_ROUTERS = (
    predict_router,
    health_router,
    model_info_router,
    classify_router,
    assess_router,
    plant_advice_router,
    plant_advice_llm_router,
    gee_router,
    external_data_router,
    chatbot_router,
)


def include_api_routes(app) -> None:
    for api_router in API_ROUTERS:
        app.include_router(api_router, prefix=API_PREFIX)
