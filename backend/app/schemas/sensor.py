"""传感器相关的 Pydantic 模型。"""

from pydantic import BaseModel, ConfigDict, Field


class LightData(BaseModel):
    """光照传感器数据。"""
    deviceId: str = "xg_lamp_001"
    ambientLight: int = Field(..., ge=0, le=65535, description="环境光照度（0-65535 lux）")
    timestamp: str | None = None


class VisionData(BaseModel):
    """视觉传感器数据 — 冻结契约：恰好四个字段，禁止额外字段。"""
    model_config = ConfigDict(extra="forbid")

    userPresent: bool
    headDown: bool
    headDownDuration: int = Field(..., ge=0)
    focusScore: int = Field(..., ge=0, le=100)


class SyncRecord(BaseModel):
    """离线同步记录。"""
    ambientLight: int | None = Field(None, ge=0, le=65535)
    userPresent: bool | None = None
    headDown: bool | None = None
    headDownDuration: int | None = None
    focusScore: int | None = Field(None, ge=0, le=100)
    timestamp: str


class OfflineSyncData(BaseModel):
    """离线同步数据。"""
    deviceId: str = "xg_lamp_001"
    records: list[SyncRecord]