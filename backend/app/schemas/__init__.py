"""Schema definitions for the AI Study Lamp backend API."""

from app.schemas.response import APIResponse, ErrorCode, error_response, get_http_status
from app.schemas.enums import StudyState, LightMode, LightEffect, ControlSource
from app.schemas.sensor import LightData, VisionData, SyncRecord, OfflineSyncData
from app.schemas.light import LightControl, LightStatus
from app.schemas.study import StudyStatus, StudySessionDetail, StudySessionList
from app.schemas.ai import ChatRequest, ChatResponse, ReportSummaryRequest, PresetMessagesResponse, StudyContext

__all__ = [
    # Response
    "APIResponse",
    "ErrorCode",
    "error_response",
    "get_http_status",
    # Enums
    "StudyState",
    "LightMode",
    "LightEffect",
    "ControlSource",
    # Sensor
    "LightData",
    "VisionData",
    "SyncRecord",
    "OfflineSyncData",
    # Light
    "LightControl",
    "LightStatus",
    # Study
    "StudyStatus",
    "StudySessionDetail",
    "StudySessionList",
    # AI
    "ChatRequest",
    "ChatResponse",
    "ReportSummaryRequest",
    "PresetMessagesResponse",
    "StudyContext",
]