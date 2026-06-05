from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, Text, DateTime
from app.database import Base


class StudySession(Base):
    __tablename__ = "study_session"

    id = Column(Integer, primary_key=True, autoincrement=True)
    start_time = Column(DateTime, default=datetime.utcnow)
    end_time = Column(DateTime, nullable=True)
    duration = Column(Integer, default=0)  # minutes
    state = Column(String(20), default="idle")  # idle/focus/night/relax/remind/away/rest
    summary = Column(Text, nullable=True)
    offline = Column(Boolean, default=False)


class SensorRecord(Base):
    __tablename__ = "sensor_record"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ambient_light = Column(Integer, default=0)
    user_present = Column(Boolean, default=False)
    head_down_alert = Column(Boolean, default=False)
    focus_score = Column(Integer, nullable=True)
    offline = Column(Boolean, default=False)
    create_time = Column(DateTime, default=datetime.utcnow)


class LightControlLog(Base):
    __tablename__ = "light_control_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    mode = Column(String(20))  # focus/night/supplement/relax/remind/eco
    brightness = Column(Integer, default=180)
    color = Column(String(20), default="white")
    source = Column(String(20), default="rule")  # rule/ai/manual
    reason = Column(Text, nullable=True)
    create_time = Column(DateTime, default=datetime.utcnow)


class AIAdviceLog(Base):
    __tablename__ = "ai_advice_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_input = Column(Text, nullable=True)
    detected_state = Column(String(20), nullable=True)
    advice = Column(Text, nullable=True)
    create_time = Column(DateTime, default=datetime.utcnow)
