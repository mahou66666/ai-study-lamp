"""学习会话相关的 Pydantic 模型。"""

from pydantic import BaseModel

from app.schemas.enums import StudyState


class StudyStatus(BaseModel):
    """学习状态响应。"""
    state: str
    durationSec: int
    ambientLightLux: int
    personPresent: bool
    headDown: bool
    suggestion: str


class StudySessionDetail(BaseModel):
    """学习会话详情。"""
    sessionId: int
    startTime: str
    endTime: str | None
    durationMin: int | None
    state: str
    summary: str | None
    createdAt: str


class StudySessionList(BaseModel):
    """学习会话列表项。"""
    sessionId: int
    startTime: str
    endTime: str | None
    durationMin: int | None
    state: str
    createdAt: str