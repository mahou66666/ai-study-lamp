from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.study import LightControlLog
from app.schemas.response import APIResponse, ErrorCode, error_response
from app.schemas.light import LightControl, LightStatus
from app.services.light_service import LightService, light_service

router = APIRouter(prefix="/api/light", tags=["light"])


def get_light_service() -> LightService:
    """依赖注入：获取灯光服务单例。"""
    return light_service


@router.post("/control", response_model=APIResponse[dict])
def control_light(
    cmd: LightControl,
    db: Session = Depends(get_db),
    ls: LightService = Depends(get_light_service)
):
    """控制灯光模式和亮度。"""
    try:
        result = ls.apply(
            mode=cmd.mode.value if cmd.mode else None,
            brightness=cmd.brightness,
            color=cmd.color,
            effect=cmd.effect.value if cmd.effect else None,
            source=cmd.source.value,
            reason=cmd.reason,
            db=db,
            session_id=cmd.sessionId
        )
        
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


@router.get("/status", response_model=APIResponse[LightStatus])
def get_light_status(ls: LightService = Depends(get_light_service)):
    """获取当前灯光状态。"""
    status = ls.get_status()
    return APIResponse(
        code=0,
        data=status,
        message="ok"
    )


@router.get("/logs", response_model=APIResponse[list])
def get_light_logs(
    session_id: int | None = None,
    limit: int = 50,
    db: Session = Depends(get_db)
):
    """获取灯光控制日志。"""
    try:
        query = db.query(LightControlLog)
        if session_id:
            query = query.filter(LightControlLog.session_id == session_id)
        logs = query.order_by(LightControlLog.created_at.desc()).limit(limit).all()
        
        result = []
        for log in logs:
            result.append({
                "id": log.id,
                "sessionId": log.session_id,
                "mode": log.mode,
                "brightness": log.brightness,
                "color": log.color,
                "effect": log.effect,
                "source": log.source,
                "triggerReason": log.trigger_reason,
                "createdAt": log.created_at.strftime("%Y-%m-%d %H:%M:%S")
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