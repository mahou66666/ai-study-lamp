from datetime import datetime
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.database import get_db
from app.models.study import StudySession

router = APIRouter(prefix="/api/study", tags=["study"])


class StudyStatus(BaseModel):
    studyState: str = "idle"  # idle/focus/night/relax/remind/away/rest
    studyDuration: int = 0  # minutes
    ambientLight: int = 0
    userPresent: bool = False
    headDownAlert: bool = False


# In-memory study state
_current_session_id: int | None = None
_study_start_time: datetime | None = None
_current_state = StudyStatus()


@router.post("/start")
def start_study(db: Session = Depends(get_db)):
    global _current_session_id, _study_start_time, _current_state
    if _current_session_id is not None:
        return {"status": "error", "message": "Study already in progress"}

    session = StudySession(start_time=datetime.utcnow(), state="focus")
    db.add(session)
    db.commit()
    db.refresh(session)

    _current_session_id = session.id
    _study_start_time = session.start_time
    _current_state = StudyStatus(studyState="focus", studyDuration=0)

    return {
        "status": "ok",
        "sessionId": session.id,
        "state": "focus",
    }


@router.post("/end")
def end_study(db: Session = Depends(get_db)):
    global _current_session_id, _study_start_time, _current_state
    if _current_session_id is None:
        return {"status": "error", "message": "No study in progress"}

    session = db.query(StudySession).filter_by(id=_current_session_id).first()
    if session:
        session.end_time = datetime.utcnow()
        if _study_start_time:
            session.duration = int(
                (session.end_time - _study_start_time).total_seconds() / 60
            )
        session.state = _current_state.studyState
        db.commit()

    session_id = _current_session_id
    duration = session.duration if session else 0

    _current_session_id = None
    _study_start_time = None
    _current_state = StudyStatus()

    return {
        "status": "ok",
        "sessionId": session_id,
        "duration": duration,
    }


@router.get("/status")
def get_study_status():
    global _current_state, _study_start_time
    if _study_start_time:
        elapsed = int((datetime.utcnow() - _study_start_time).total_seconds() / 60)
        _current_state.studyDuration = elapsed
    return _current_state.model_dump()


@router.post("/state")
def update_study_state(state: str, db: Session = Depends(get_db)):
    global _current_state, _current_session_id
    _current_state.studyState = state
    if _current_session_id:
        session = db.query(StudySession).filter_by(id=_current_session_id).first()
        if session:
            session.state = state
            db.commit()
    return {"status": "ok", "state": state}
