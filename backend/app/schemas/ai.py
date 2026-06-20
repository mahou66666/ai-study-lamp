"""AI 相关的 Pydantic 模型。"""

from pydantic import BaseModel


class StudyContext(BaseModel):
    """学习上下文信息。"""
    studyDuration: int | None = None
    ambientLight: int | None = None
    userPresent: bool | None = None
    headDownAlert: bool = False
    focusScore: int | None = None


class ChatRequest(BaseModel):
    """AI 对话请求。"""
    message: str
    sessionId: int | None = None
    context: StudyContext | None = None


class ChatResponse(BaseModel):
    """AI 对话响应。"""
    state: str
    lightMode: str
    brightness: int
    suggestion: str
    adviceId: int


class ReportSummaryRequest(BaseModel):
    """报告总结请求。"""
    sessionId: int


class PresetMessagesResponse(BaseModel):
    """预设消息响应。"""
    messages: list[str]