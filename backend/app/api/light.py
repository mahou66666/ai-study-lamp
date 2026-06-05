from datetime import datetime
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.database import get_db
from app.models.study import LightControlLog

router = APIRouter(prefix="/api/light", tags=["light"])


class LightControl(BaseModel):
    mode: str = "focus"  # focus/night/supplement/relax/remind/eco
    color: str = "white"
    brightness: int = 180
    effect: str = "stable"
    source: str = "rule"  # rule/ai/manual
    reason: str | None = None


class LightStatus(BaseModel):
    mode: str = "focus"
    color: str = "white"
    brightness: int = 180
    effect: str = "stable"


# In-memory light state (in production this would sync with ESP32)
_current_state = LightStatus()


@router.post("/control")
def control_light(cmd: LightControl, db: Session = Depends(get_db)):
    global _current_state
    _current_state = LightStatus(
        mode=cmd.mode,
        color=cmd.color,
        brightness=cmd.brightness,
        effect=cmd.effect,
    )

    log = LightControlLog(
        mode=cmd.mode,
        brightness=cmd.brightness,
        color=cmd.color,
        source=cmd.source,
        reason=cmd.reason,
        create_time=datetime.utcnow(),
    )
    db.add(log)
    db.commit()

    return {
        "status": "ok",
        "current": _current_state.model_dump(),
        "log_id": log.id,
    }


@router.get("/status")
def get_light_status():
    return _current_state.model_dump()
