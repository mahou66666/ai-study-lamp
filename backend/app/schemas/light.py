"""灯光相关的 Pydantic 模型。"""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.enums import LightMode, LightEffect, ControlSource


class LightControl(BaseModel):
    """灯光控制请求。"""
    mode: LightMode | None = None
    color: str | None = None
    brightness: int | None = Field(None, ge=0, le=255, description="亮度值（0-255）")
    effect: LightEffect | None = None
    source: ControlSource = ControlSource.MANUAL
    reason: str | None = None
    sessionId: int | None = None


class LightStatus(BaseModel):
    """灯光状态响应 — 冻结契约：data 恰好四个字段。"""
    model_config = ConfigDict(extra="forbid")

    mode: LightMode
    brightness: int = Field(..., ge=0, le=255)
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")
    effect: LightEffect