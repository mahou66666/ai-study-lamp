from app.api.sensor import router as sensor_router
from app.api.light import router as light_router
from app.api.study import router as study_router
from app.api.ai import router as ai_router
from app.api.report import router as report_router

__all__ = ["sensor_router", "light_router", "study_router", "ai_router", "report_router"]
