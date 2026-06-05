from datetime import datetime
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.database import get_db
from app.models.study import SensorRecord

router = APIRouter(prefix="/api/sensor", tags=["sensor"])


class LightData(BaseModel):
    deviceId: str = "xg_lamp_001"
    ambientLight: int
    timestamp: str | None = None


class VisionData(BaseModel):
    userPresent: bool
    headDown: bool
    headDownDuration: int = 0
    focusScore: int | None = None
    timestamp: str | None = None


class OfflineSyncData(BaseModel):
    records: list[LightData | VisionData]
    deviceId: str = "xg_lamp_001"


@router.post("/light")
def receive_light_data(data: LightData, db: Session = Depends(get_db)):
    record = SensorRecord(
        ambient_light=data.ambientLight,
        create_time=datetime.utcnow(),
    )
    db.add(record)
    db.commit()
    return {"status": "ok", "id": record.id}


@router.post("/vision")
def receive_vision_data(data: VisionData, db: Session = Depends(get_db)):
    record = SensorRecord(
        user_present=data.userPresent,
        head_down_alert=data.headDown,
        focus_score=data.focusScore,
        create_time=datetime.utcnow(),
    )
    db.add(record)
    db.commit()
    return {"status": "ok", "id": record.id}


@router.post("/sync")
def sync_offline_data(data: OfflineSyncData, db: Session = Depends(get_db)):
    count = 0
    for record in data.records:
        if hasattr(record, "ambientLight"):
            sr = SensorRecord(
                ambient_light=record.ambientLight,
                offline=True,
                create_time=datetime.utcnow(),
            )
        else:
            sr = SensorRecord(
                user_present=record.userPresent,
                head_down_alert=record.headDown,
                offline=True,
                create_time=datetime.utcnow(),
            )
        db.add(sr)
        count += 1
    db.commit()
    return {"status": "ok", "synced": count}
