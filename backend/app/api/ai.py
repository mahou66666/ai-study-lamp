from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.study import AIAdviceLog, StudySession, SensorRecord
from app.services.ai_agent import AIAgentService
from app.services.light_service import default_color_for_mode, light_service
from app.schemas.response import APIResponse, ErrorCode, error_response, get_http_status
from app.schemas.ai import ChatRequest, ChatResponse, ReportSummaryRequest, PresetMessagesResponse, StudyContext
from app.utils.timeutil import utcnow

router = APIRouter(prefix="/api/ai", tags=["ai"])

ai_service = AIAgentService()

# States that AI must NOT override light for
AI_BLOCKED_STATES = {"away", "posture_warn"}


@router.post("/chat", response_model=APIResponse[ChatResponse])
async def chat(request: ChatRequest, db: Session = Depends(get_db)):
    """AI对话接口。

    安全规则: away / posture_warn 状态下 AI 只返回建议，不执行灯光控制。
    """
    try:
        # Resolve effective session (fallback to active if passed ID is invalid)
        session = None
        if request.sessionId:
            session = db.get(StudySession, request.sessionId)
        if not session:
            session = _get_active_session(db)
        effective_session_id = session.id if session else None

        context = None
        if request.context:
            context = request.context.model_dump(exclude_none=True)
        elif effective_session_id:
            context = _get_live_context(effective_session_id, db)

        result = await ai_service.chat(
            user_message=request.message,
            context=context,
            session_id=str(effective_session_id) if effective_session_id else None,
        )

        # Safety gate: away / posture_warn blocks AI light + state override
        blocked = session and session.state in AI_BLOCKED_STATES

        # Log AI advice (always)
        log = AIAdviceLog(
            session_id=effective_session_id,
            user_input=request.message,
            detected_state=result.get("state", ""),
            advice=result.get("suggestion", ""),
            light_mode=result.get("lightMode", ""),
            brightness=result.get("brightness", 0),
            created_at=utcnow(),
        )
        db.add(log)

        if not blocked:
            # 持久化 AI 推荐的学习状态（在控灯之前，避免 commit 时序问题）
            if session:
                ai_state = result.get("state")
                if ai_state and ai_state not in AI_BLOCKED_STATES:
                    session.state = ai_state
                    session.updated_at = utcnow()

            # AI 灯光控制
            light_mode = result.get("lightMode")
            brightness = result.get("brightness", 0)
            if light_mode:
                effect = "breathing" if "breath" in light_mode else "blink" if "blink" in light_mode else "stable"
                light_service.apply(
                    mode=light_mode, brightness=brightness,
                    color=default_color_for_mode(light_mode),
                    effect=effect,
                    source="ai",
                    reason=f"AI建议: {result.get('suggestion', '')[:50]}",
                    db=db, session_id=effective_session_id,
                )

        db.commit()
        db.refresh(log)

        return APIResponse(
            code=0,
            data=ChatResponse(
                state=result.get("state", "focus"),
                lightMode=result.get("lightMode", ""),
                brightness=result.get("brightness", 0),
                suggestion=result.get("suggestion", ""),
                adviceId=log.id,
            ),
            message="ok"
        )
    except Exception:
        raise HTTPException(
            status_code=get_http_status(ErrorCode.AI_SERVICE_UNAVAILABLE),
            detail=error_response(
                ErrorCode.AI_SERVICE_UNAVAILABLE,
                "AI服务不可用"
            ).model_dump()
        )


@router.post("/report-summary", response_model=APIResponse[dict])
async def report_summary(request: ReportSummaryRequest, db: Session = Depends(get_db)):
    """生成学习会话的AI总结。"""
    try:
        session = db.query(StudySession).filter_by(id=request.sessionId).first()
        if not session:
            raise HTTPException(
                status_code=get_http_status(ErrorCode.SESSION_NOT_FOUND),
                detail=error_response(
                    ErrorCode.SESSION_NOT_FOUND,
                    "学习会话不存在"
                ).model_dump()
            )

        sensor_records = (
            db.query(SensorRecord)
            .filter(SensorRecord.session_id == request.sessionId)
            .all()
        )

        data = {
            "duration": session.duration_min or 0,
            "headDownAlerts": sum(1 for r in sensor_records if r.head_down),
            "lowLightEvents": sum(1 for r in sensor_records if r.ambient_light_lux and r.ambient_light_lux < 300),
            "awayEvents": sum(1 for r in sensor_records if not r.person_present),
        }

        summary = await ai_service.generate_report_summary(data)

        session.summary = summary
        db.commit()

        return APIResponse(
            code=0,
            data={"summary": summary, "sessionId": request.sessionId},
            message="ok"
        )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=500,
            detail=error_response(
                ErrorCode.DATABASE_ERROR,
                "数据库操作失败"
            ).model_dump()
        )


@router.get("/preset", response_model=APIResponse[PresetMessagesResponse])
def get_preset_messages():
    """返回离线模式下的预设鼓励消息。"""
    return APIResponse(
        code=0,
        data=PresetMessagesResponse(
            messages=[
                "坚持就是胜利，你已经很棒了！",
                "适当休息是为了更好地出发。",
                "专注当下，每一分钟都算数。",
                "学习是一场马拉松，保持自己的节奏。",
                "累了就休息，困了就睡，清醒时全力以赴。",
                "你今天比昨天多学了一点，这就是进步。",
                "别给自己太大压力，按自己的步调来。",
                "心光一直在，陪你度过每一个自习的夜晚。",
            ]
        ),
        message="ok"
    )


@router.post("/session/clear", response_model=APIResponse[dict])
def clear_session(sessionId: int):
    """清除学习会话的对话历史。"""
    ai_service.clear_session(str(sessionId))
    return APIResponse(
        code=0,
        data={"sessionId": sessionId},
        message="ok"
    )


def _get_active_session(db: Session) -> StudySession | None:
    """获取当前进行中的学习会话。"""
    return (
        db.query(StudySession)
        .filter(StudySession.end_time.is_(None))
        .order_by(StudySession.start_time.desc())
        .first()
    )


def _get_live_context(session_id: int, db: Session) -> dict | None:
    """Fetch current study state from DB to provide context to AI."""
    session = db.query(StudySession).filter_by(id=session_id).first()
    if not session:
        return None

    latest_sensor = (
        db.query(SensorRecord)
        .filter(SensorRecord.session_id == session_id)
        .order_by(SensorRecord.created_at.desc())
        .first()
    )

    context = {}
    if session.start_time and not session.end_time:
        start_time = session.start_time
        if start_time.tzinfo is None:
            start_time = start_time.replace(tzinfo=timezone.utc)
        delta = utcnow() - start_time
        context["studyDuration"] = int(delta.total_seconds() / 60)

    if latest_sensor:
        if latest_sensor.ambient_light_lux:
            context["ambientLight"] = latest_sensor.ambient_light_lux
        context["userPresent"] = latest_sensor.person_present
        context["headDownAlert"] = latest_sensor.head_down
        context["focusScore"] = latest_sensor.focus_score

    return context if context else None
