from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models.study import StudySession, SensorRecord, LightControlLog, AIAdviceLog
from app.schemas.response import APIResponse, ErrorCode, error_response
from app.utils.timeutil import utcnow, to_beijing_str, beijing_today_start, beijing_date_range

router = APIRouter(prefix="/api/report", tags=["report"])


@router.get("/today", response_model=APIResponse[dict])
def get_today_report(db: Session = Depends(get_db)):
    """获取今日学习报告。"""
    try:
        today_start, today_end = beijing_date_range(days=1)

        sessions = (
            db.query(StudySession)
            .filter(
                StudySession.start_time >= today_start,
                StudySession.end_time.isnot(None)
            )
            .all()
        )

        total_duration = sum(s.duration_min or 0 for s in sessions)
        session_count = len(sessions)

        sensor_records = (
            db.query(SensorRecord)
            .filter(SensorRecord.created_at >= today_start)
            .all()
        )

        head_down_count = sum(1 for r in sensor_records if r.head_down)
        low_light_count = sum(1 for r in sensor_records if r.ambient_light_lux and r.ambient_light_lux < 300)
        away_count = sum(1 for r in sensor_records if r.person_present is False)

        advices = (
            db.query(AIAdviceLog)
            .filter(AIAdviceLog.created_at >= today_start)
            .order_by(AIAdviceLog.created_at.desc())
            .limit(3)
            .all()
        )

        suggestions = [
            {"advice": a.advice, "time": to_beijing_str(a.created_at)[11:16]}
            for a in advices
        ]

        beijing_today = to_beijing_str(utcnow())[:10]

        return APIResponse(
            code=0,
            data={
                "date": beijing_today,
                "totalDurationMin": total_duration,
                "sessionCount": session_count,
                "headDownCount": head_down_count,
                "lowLightCount": low_light_count,
                "awayCount": away_count,
                "suggestions": suggestions,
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


@router.get("/habits", response_model=APIResponse[dict])
def get_habit_profile(db: Session = Depends(get_db)):
    """获取学习习惯分析数据（过去7天）。"""
    try:
        today_start = beijing_today_start()

        daily_data = []
        for i in range(7):
            day_start = today_start - timedelta(days=i)
            day_end = day_start + timedelta(days=1)
            sessions = (
                db.query(StudySession)
                .filter(
                    StudySession.start_time >= day_start,
                    StudySession.start_time < day_end,
                    StudySession.end_time.isnot(None)
                )
                .all()
            )
            total = sum(s.duration_min or 0 for s in sessions)
            beijing_day = day_start + timedelta(hours=8)
            daily_data.append({
                "date": beijing_day.strftime("%Y-%m-%d"),
                "dayOfWeek": ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][beijing_day.weekday()],
                "durationMin": total,
            })

        daily_data.reverse()

        week_ago = today_start - timedelta(days=7)
        hour_distribution = {str(h): 0 for h in range(24)}

        week_sessions = (
            db.query(StudySession)
            .filter(
                StudySession.start_time >= week_ago,
                StudySession.end_time.isnot(None)
            )
            .all()
        )
        for s in week_sessions:
            if s.start_time:
                beijing_hour = (s.start_time + timedelta(hours=8)).hour
                if 0 <= beijing_hour < 24:
                    hour_distribution[str(beijing_hour)] += s.duration_min or 0

        head_down_trend = []
        for i in range(7):
            day_start = today_start - timedelta(days=i)
            day_end = day_start + timedelta(days=1)
            beijing_day = day_start + timedelta(hours=8)
            count = (
                db.query(SensorRecord)
                .filter(
                    SensorRecord.created_at >= day_start,
                    SensorRecord.created_at < day_end,
                    SensorRecord.head_down == True,
                )
                .count()
            )
            head_down_trend.append({"date": beijing_day.strftime("%Y-%m-%d"), "count": count})
        head_down_trend.reverse()

        return APIResponse(
            code=0,
            data={
                "dailyDuration": daily_data,
                "hourDistribution": hour_distribution,
                "headDownTrend": head_down_trend,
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


@router.get("/health", response_model=APIResponse[dict])
def system_health(db: Session = Depends(get_db)):
    """系统健康检查。"""
    active_session = None
    db_ok = True
    
    try:
        active_session = (
            db.query(StudySession)
            .filter(StudySession.end_time.is_(None))
            .first()
        )
    except Exception:
        db_ok = False

    return APIResponse(
        code=0,
        data={
            "status": "ok" if db_ok else "degraded",
            "database": "connected" if db_ok else "disconnected",
            "activeSession": active_session is not None,
            "timestamp": to_beijing_str(utcnow()),
        },
        message="ok"
    )


@router.get("/session/{session_id}", response_model=APIResponse[dict])
def get_session_report(session_id: int, db: Session = Depends(get_db)):
    """获取单个学习会话的详细报告。"""
    try:
        session = db.query(StudySession).filter_by(id=session_id).first()
        
        if not session:
            raise HTTPException(
                status_code=404,
                detail=error_response(
                    ErrorCode.SESSION_NOT_FOUND,
                    "学习会话不存在"
                ).model_dump()
            )

        sensor_records = (
            db.query(SensorRecord)
            .filter(SensorRecord.session_id == session_id)
            .order_by(SensorRecord.created_at)
            .all()
        )

        light_logs = (
            db.query(LightControlLog)
            .filter(LightControlLog.session_id == session_id)
            .order_by(LightControlLog.created_at)
            .all()
        )

        ai_advices = (
            db.query(AIAdviceLog)
            .filter(AIAdviceLog.session_id == session_id)
            .order_by(AIAdviceLog.created_at)
            .all()
        )

        head_down_count = sum(1 for r in sensor_records if r.head_down)
        avg_focus_score = sum(r.focus_score or 0 for r in sensor_records) / len(sensor_records) if sensor_records else 0
        avg_ambient_light = sum(r.ambient_light_lux or 0 for r in sensor_records) / len(sensor_records) if sensor_records else 0

        return APIResponse(
            code=0,
            data={
                "sessionId": session.id,
                "startTime": to_beijing_str(session.start_time),
                "endTime": to_beijing_str(session.end_time) if session.end_time else None,
                "durationMin": session.duration_min,
                "state": session.state,
                "summary": session.summary,
                "stats": {
                    "headDownCount": head_down_count,
                    "avgFocusScore": round(avg_focus_score, 1),
                    "avgAmbientLightLux": round(avg_ambient_light, 1),
                    "sensorRecordCount": len(sensor_records),
                    "lightControlCount": len(light_logs),
                    "aiAdviceCount": len(ai_advices),
                }
            },
            message="ok"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=error_response(
                ErrorCode.DATABASE_ERROR,
                "数据库操作失败"
            ).model_dump()
        )