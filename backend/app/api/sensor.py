from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.response import APIResponse, ErrorCode, error_response
from app.schemas.sensor import LightData, VisionData, OfflineSyncData
from app.services.sensor_service import sensor_service
from app.utils.timeutil import utcnow, to_utc

router = APIRouter(prefix="/api/sensor", tags=["sensor"])


@router.post("/light", response_model=APIResponse[dict])
def receive_light_data(data: LightData, db: Session = Depends(get_db)):
    """接收光照传感器数据。"""
    try:
        # 1. 校验 ambientLight 范围
        if not (0 <= data.ambientLight <= 65535):
            raise HTTPException(
                status_code=get_http_status(ErrorCode.BAD_REQUEST),
                detail=error_response(
                    ErrorCode.BAD_REQUEST,
                    "ambientLight 超出范围（0-65535）"
                ).model_dump()
            )

        # 2. 获取当前会话ID
        session_id = sensor_service.get_current_session_id(db)

        # 3. 写入 sensor_record
        timestamp = to_utc(datetime.strptime(data.timestamp, "%Y-%m-%d %H:%M:%S")) if data.timestamp else None
        record = sensor_service.save_light_data(
            ambient_light=data.ambientLight,
            device_id=data.deviceId,
            db=db,
            timestamp=timestamp,
            session_id=session_id
        )

        # 4. 调用规则引擎
        actions = (
            sensor_service.process_sensor_data(db, session_id)
            if session_id is not None
            else []
        )

        return APIResponse(
            code=0,
            data={
                "recordId": record.id,
                "actions": actions
            },
            message="ok"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=error_response(
                ErrorCode.DATABASE_ERROR,
                "数据库操作失败"
            ).model_dump()
        )


@router.post("/vision", response_model=APIResponse[dict])
def receive_vision_data(data: VisionData, db: Session = Depends(get_db)):
    """接收视觉传感器数据 — 冻结契约：4 字段，禁止额外字段。"""
    try:
        # 1. 获取当前会话ID
        session_id = sensor_service.get_current_session_id(db)

        # 2. 写入 sensor_record（Pydantic 已校验范围）
        record = sensor_service.save_vision_data(
            user_present=data.userPresent,
            head_down=data.headDown,
            head_down_duration=data.headDownDuration,
            focus_score=data.focusScore,
            db=db,
            session_id=session_id,
        )

        # 3. 调用规则引擎（视觉数据需要补充光照数据）
        actions = (
            sensor_service.process_sensor_data(
                db,
                session_id,
                is_vision_data=True,
            )
            if session_id is not None
            else []
        )

        return APIResponse(
            code=0,
            data={
                "recordId": record.id,
                "actions": actions,
            },
            message="ok",
        )
    except HTTPException:
        raise
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=error_response(
                ErrorCode.DATABASE_ERROR,
                f"数据库操作失败: {e}"
            ).model_dump()
        )


@router.post("/sync", response_model=APIResponse[dict])
def sync_offline_data(data: OfflineSyncData, db: Session = Depends(get_db)):
    """离线数据同步（ESP32离线恢复后批量补传）。"""
    try:
        # 1. 遍历 records，按类型写入 sensor_record（offline=True）
        synced = sensor_service.save_offline_records(
            records=[r.model_dump() for r in data.records],
            device_id=data.deviceId,
            db=db
        )

        # 2. 不调用规则引擎——离线数据是历史快照，回放规则无意义

        return APIResponse(
            code=0,
            data={"synced": synced},
            message="ok"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=error_response(
                ErrorCode.DATABASE_ERROR,
                "数据库操作失败"
            ).model_dump()
        )


@router.get("/records", response_model=APIResponse[list])
def get_sensor_records(
    session_id: int | None = None,
    limit: int = 50,
    db: Session = Depends(get_db)
):
    """获取传感器记录列表。"""
    from app.models.study import SensorRecord

    try:
        query = db.query(SensorRecord)
        if session_id:
            query = query.filter(SensorRecord.session_id == session_id)
        records = query.order_by(SensorRecord.created_at.desc()).limit(limit).all()

        result = []
        for record in records:
            result.append({
                "id": record.id,
                "sessionId": record.session_id,
                "ambientLightLux": record.ambient_light_lux,
                "personPresent": record.person_present,
                "headDown": record.head_down,
                "headDownDuration": record.head_down_duration_s,
                "focusScore": record.focus_score,
                "offline": record.offline,
                "createdAt": record.created_at.strftime("%Y-%m-%d %H:%M:%S")
            })

        return APIResponse(
            code=0,
            data=result,
            message="ok"
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=error_response(
                ErrorCode.DATABASE_ERROR,
                "数据库操作失败"
            ).model_dump()
        )
