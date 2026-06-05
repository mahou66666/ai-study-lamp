"""
心光伴学 — AI Multimodal Study Lamp Backend
FastAPI application with sensor ingestion, light control,
study session management, AI agent, and report generation.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.database import init_db
from app.api.sensor import router as sensor_router
from app.api.light import router as light_router
from app.api.study import router as study_router
from app.api.ai import router as ai_router
from app.api.report import router as report_router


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

app.include_router(sensor_router)
app.include_router(light_router)
app.include_router(study_router)
app.include_router(ai_router)
app.include_router(report_router)


@app.get("/")
def root():
    return {"service": "心光伴学 API", "version": "0.1.0", "status": "running"}
