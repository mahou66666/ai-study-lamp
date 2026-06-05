from datetime import datetime, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models.study import StudySession, SensorRecord, AIAdviceLog

router = APIRouter(prefix="/api/report", tags=["report"])


@router.get("/today")
def get_today_report(db: Session = Depends(get_db)):
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    sessions = (
        db.query(StudySession)
        .filter(StudySession.start_time >= today)
        .all()
    )

    total_duration = sum(s.duration or 0 for s in sessions)
    session_count = len(sessions)

    sensor_records = (
        db.query(SensorRecord)
        .filter(SensorRecord.create_time >= today)
        .all()
    )

    head_down_count = sum(1 for r in sensor_records if r.head_down_alert)
    low_light_count = sum(1 for r in sensor_records if r.ambient_light < 300)
    away_count = sum(1 for r in sensor_records if not r.user_present)

    advices = (
        db.query(AIAdviceLog)
        .filter(AIAdviceLog.create_time >= today)
        .all()
    )

    return {
        "date": today.strftime("%Y-%m-%d"),
        "totalDuration": total_duration,
        "sessionCount": session_count,
        "headDownAlerts": head_down_count,
        "lowLightEvents": low_light_count,
        "awayEvents": away_count,
        "restReminders": session_count * 2,  # placeholder
        "adviceSummary": [a.advice for a in advices[-3:]],
    }


@router.get("/habits")
def get_habit_profile(db: Session = Depends(get_db)):
    """Return learning habit profile data for charts."""
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    week_ago = today - timedelta(days=7)

    # Daily duration for the past 7 days
    daily_data = []
    for i in range(7):
        day = today - timedelta(days=i)
        next_day = day + timedelta(days=1)
        sessions = (
            db.query(StudySession)
            .filter(StudySession.start_time >= day, StudySession.start_time < next_day)
            .all()
        )
        total = sum(s.duration or 0 for s in sessions)
        daily_data.append({
            "date": day.strftime("%m-%d"),
            "weekday": ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][day.weekday()],
            "duration": total,
        })

    daily_data.reverse()

    # Hourly distribution this week
    hour_distribution = {}
    for h in range(24):
        hour_distribution[f"{h:02d}:00"] = 0

    week_sessions = (
        db.query(StudySession)
        .filter(StudySession.start_time >= week_ago)
        .all()
    )
    for s in week_sessions:
        if s.start_time:
            hour_key = f"{s.start_time.hour:02d}:00"
            if hour_key in hour_distribution:
                hour_distribution[hour_key] += s.duration or 0

    # Head-down trend (simplified)
    head_down_trend = []
    for i in range(7):
        day = today - timedelta(days=i)
        next_day = day + timedelta(days=1)
        count = (
            db.query(SensorRecord)
            .filter(
                SensorRecord.create_time >= day,
                SensorRecord.create_time < next_day,
                SensorRecord.head_down_alert == True,
            )
            .count()
        )
        head_down_trend.append({"date": day.strftime("%m-%d"), "count": count})
    head_down_trend.reverse()

    return {
        "dailyDuration": daily_data,
        "hourDistribution": hour_distribution,
        "headDownTrend": head_down_trend,
    }


@router.get("/health")
def system_health(db: Session = Depends(get_db)):
    try:
        db.execute(func.now())
        db_ok = True
    except Exception:
        db_ok = False

    return {
        "status": "ok" if db_ok else "degraded",
        "database": "connected" if db_ok else "disconnected",
        "timestamp": datetime.utcnow().isoformat(),
    }
