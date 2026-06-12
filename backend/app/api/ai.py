from datetime import datetime
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.database import get_db
from app.models.study import AIAdviceLog, StudySession, SensorRecord
from app.services.ai_agent import AIAgentService

router = APIRouter(prefix="/api/ai", tags=["ai"])

ai_service = AIAgentService()


class StudyContext(BaseModel):
    studyDuration: int | None = None
    ambientLight: int | None = None
    userPresent: bool | None = None
    headDownAlert: bool = False
    focusScore: int | None = None


class ChatRequest(BaseModel):
    message: str
    sessionId: int | None = None  # study_session DB id
    context: StudyContext | None = None


class ChatResponse(BaseModel):
    state: str
    lightMode: str
    brightness: int
    suggestion: str


class ReportSummaryRequest(BaseModel):
    sessionId: int


@router.post("/chat")
async def chat(request: ChatRequest, db: Session = Depends(get_db)):
    # Build context dict from request or from live DB state
    context = None
    if request.context:
        context = request.context.model_dump(exclude_none=True)
    elif request.sessionId:
        context = _get_live_context(request.sessionId, db)

    result = await ai_service.chat(
        user_message=request.message,
        context=context,
        session_id=str(request.sessionId) if request.sessionId else None,
    )

    log = AIAdviceLog(
        user_input=request.message,
        detected_state=result.get("state", ""),
        advice=result.get("suggestion", ""),
        create_time=datetime.utcnow(),
    )
    db.add(log)
    db.commit()

    return result


@router.post("/report-summary")
async def report_summary(request: ReportSummaryRequest, db: Session = Depends(get_db)):
    """Generate an AI summary for a completed study session."""
    session = db.query(StudySession).filter_by(id=request.sessionId).first()
    if not session:
        return {"summary": "未找到该学习记录"}

    # Collect session stats from related sensor records
    sensor_records = (
        db.query(SensorRecord)
        .filter(
            SensorRecord.create_time >= session.start_time,
            SensorRecord.create_time <= (session.end_time or datetime.utcnow()),
        )
        .all()
    )

    data = {
        "duration": session.duration or 0,
        "headDownAlerts": sum(1 for r in sensor_records if r.head_down_alert),
        "lowLightEvents": sum(1 for r in sensor_records if r.ambient_light and r.ambient_light < 300),
        "awayEvents": sum(1 for r in sensor_records if not r.user_present),
    }

    summary = await ai_service.generate_report_summary(data)

    # Save summary to session
    session.summary = summary
    db.commit()

    return {"summary": summary, "sessionId": request.sessionId}


@router.get("/preset")
def get_preset_messages():
    """Return preset encouraging messages for offline mode."""
    return {
        "messages": [
            "坚持就是胜利，每一步都在靠近目标。",
            "学习就像种树，最好的时间是十年前，其次是现在。",
            "累了就休息一下，但别忘了回来继续。",
            "专注的你，比任何时候都更接近梦想。",
            "今天的努力，是明天幸运的伏笔。",
            "深呼吸，放松，然后继续前进。",
            "学习是一场马拉松，保持自己的节奏。",
            "每一个不放弃的夜晚，都在为未来铺路。",
        ]
    }


@router.post("/session/clear")
def clear_session(sessionId: int):
    """Clear conversation history for a study session."""
    ai_service.clear_session(str(sessionId))
    return {"status": "ok", "sessionId": sessionId}


def _get_live_context(session_id: int, db: Session) -> dict | None:
    """Fetch current study state from DB to provide context to AI."""
    session = db.query(StudySession).filter_by(id=session_id).first()
    if not session:
        return None

    latest_sensor = (
        db.query(SensorRecord)
        .order_by(SensorRecord.create_time.desc())
        .first()
    )

    context = {}
    if session.start_time and not session.end_time:
        delta = datetime.utcnow() - session.start_time
        context["studyDuration"] = int(delta.total_seconds() / 60)

    if latest_sensor:
        if latest_sensor.ambient_light:
            context["ambientLight"] = latest_sensor.ambient_light
        context["userPresent"] = latest_sensor.user_present
        context["headDownAlert"] = latest_sensor.head_down_alert
        context["focusScore"] = latest_sensor.focus_score

    return context if context else None
