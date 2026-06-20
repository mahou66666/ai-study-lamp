from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, Text, DateTime, Index
from app.database import Base


class StudySession(Base):
    __tablename__ = "study_session"

    id = Column(Integer, primary_key=True, autoincrement=True)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=True)
    duration_min = Column(Integer, default=0)
    state = Column(String(20), nullable=False, default="idle")
    summary = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index("idx_study_session_start", start_time),
    )


class SensorRecord(Base):
    __tablename__ = "sensor_record"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, nullable=True, index=True)
    device_id = Column(String(50), nullable=True, default="xg_lamp_001")
    ambient_light_lux = Column(Integer)
    person_present = Column(Boolean, nullable=True)
    head_down = Column(Boolean, default=False)
    head_down_duration_s = Column(Integer, default=0)
    focus_score = Column(Integer)
    offline = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class LightControlLog(Base):
    __tablename__ = "light_control_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, nullable=True, index=True)
    mode = Column(String(20), nullable=False)
    brightness = Column(Integer)
    color = Column(String(7), default="#ffffff")
    effect = Column(String(20), default="stable")
    source = Column(String(10), nullable=False, default="rule")
    trigger_reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class AIAdviceLog(Base):
    __tablename__ = "ai_advice_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, nullable=True, index=True)
    user_input = Column(Text, nullable=True)
    detected_state = Column(String(20), nullable=True)
    advice = Column(Text, nullable=True)
    light_mode = Column(String(20), nullable=True)
    brightness = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)