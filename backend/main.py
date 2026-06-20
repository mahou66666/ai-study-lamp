"""
心光伴学 — AI Multimodal Study Lamp Backend
FastAPI application with sensor ingestion, light control,
study session management, AI agent, and report generation.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import init_db, get_db
from app.api.sensor import router as sensor_router
from app.api.light import router as light_router
from app.api.study import router as study_router
from app.api.ai import router as ai_router
from app.api.report import router as report_router
from fastapi import HTTPException
from app.middleware import log_requests, global_error_handler


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="心光伴学 API",
    description="AI Multimodal Study Lamp Backend Service",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.middleware("http")(log_requests)
app.add_exception_handler(HTTPException, global_error_handler)
app.add_exception_handler(Exception, global_error_handler)

app.include_router(sensor_router)
app.include_router(light_router)
app.include_router(study_router)
app.include_router(ai_router)
app.include_router(report_router)


@app.get("/")
def root(db: Session = Depends(get_db)):
    """健康检查接口，包含数据库连通性检查。"""
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    return {
        "service": "心光伴学 API",
        "version": "0.1.0",
        "status": "running" if db_ok else "degraded",
        "database": "connected" if db_ok else "disconnected"
    }