from datetime import datetime, timezone
from math import ceil
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.study import StudySession, SensorRecord, LightControlLog
from app.services.light_service import default_color_for_mode, light_service
from app.schemas.response import APIResponse, ErrorCode, error_response, get_http_status
from app.schemas.study import StudyStatus, StudySessionDetail, StudySessionList
from app.schemas.enums import StudyState, LightMode
from app.utils.timeutil import utcnow, to_beijing_str

router = APIRouter(prefix="/api/study", tags=["study"])


def get_active_session(db: Session) -> StudySession | None:
    """获取当前进行中的学习会话。"""
    return db.query(StudySession).filter(
        StudySession.end_time.is_(None)
    ).order_by(StudySession.start_time.desc()).first()


def control_light(db: Session, mode: str, brightness: int, reason: str, session_id: int | None = None):
    """控制灯光模式。"""
    # 根据模式推断效果类型
    effect = "breathing" if "breath" in mode else "blink" if "blink" in mode else "stable"

    light_service.apply(
        mode=mode,
        brightness=brightness,
        color=default_color_for_mode(mode),
        effect=effect,
        source="rule",
        reason=reason,
        db=db,
        session_id=session_id
    )


@router.post("/start", response_model=APIResponse[dict])
def start_study(db: Session = Depends(get_db)):
    """开始学习会话。"""
    try:
        # 1. 检查是否有进行中的会话
        active_session = get_active_session(db)
        if active_session:
            raise HTTPException(
                status_code=get_http_status(ErrorCode.SESSION_IN_PROGRESS),
                detail=error_response(
                    ErrorCode.SESSION_IN_PROGRESS,
                    "学习会话已在进行中"
                ).model_dump()
            )

        # 2. 创建新 StudySession
        session = StudySession(
            start_time=utcnow(),
            state=StudyState.FOCUS.value,
            created_at=utcnow(),
            updated_at=utcnow()
        )
        db.add(session)
        db.commit()
        db.refresh(session)

        # 3. 初始化灯光为"专注白光"模式
        control_light(db, LightMode.FOCUS_WHITE.value, 180, "学习开始，切换到专注模式", session.id)

        # 4. 返回会话信息
        return APIResponse(
            code=0,
            data={
                "sessionId": session.id,
                "startTime": to_beijing_str(session.start_time),
                "state": StudyState.FOCUS.value
            },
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


@router.post("/end", response_model=APIResponse[dict])
def end_study(db: Session = Depends(get_db)):
    """结束学习会话。"""
    try:
        # 1. 查找进行中的会话
        session = get_active_session(db)
        if not session:
            raise HTTPException(
                status_code=get_http_status(ErrorCode.SESSION_NOT_FOUND),
                detail=error_response(
                    ErrorCode.SESSION_NOT_FOUND,
                    "当前没有进行中的学习会话"
                ).model_dump()
            )

        # 2. 记录 end_time
        session.end_time = utcnow()

        # 3. 计算 duration_min，向上取整
        start_time = session.start_time
        end_time = session.end_time
        if start_time.tzinfo is None:
            start_time = start_time.replace(tzinfo=timezone.utc)
        if end_time.tzinfo is None:
            end_time = end_time.replace(tzinfo=timezone.utc)
        duration_seconds = (end_time - start_time).total_seconds()
        session.duration_min = ceil(duration_seconds / 60)

        # 4. state 设为 idle
        session.state = StudyState.IDLE.value
        session.updated_at = utcnow()
        db.commit()

        # 5. 灯光切换到"节能模式"
        control_light(db, LightMode.ECO_DIM.value, 0, "学习结束，进入节能模式", session.id)

        # 6. 返回会话信息
        return APIResponse(
            code=0,
            data={
                "sessionId": session.id,
                "durationMin": session.duration_min,
                "startTime": to_beijing_str(session.start_time),
                "endTime": to_beijing_str(session.end_time)
            },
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


@router.get("/status", response_model=APIResponse[StudyStatus])
def get_study_status(db: Session = Depends(get_db)):
    """获取当前学习状态（前端每3秒轮询）。"""
    try:
        # 1. 查询当前进行中的会话
        session = get_active_session(db)
        session_filter = (
            SensorRecord.session_id == session.id
            if session
            else SensorRecord.session_id.is_(None)
        )

        # 2. 查询最近一条 sensor_record
        latest_light = (
            db.query(SensorRecord)
            .filter(
                session_filter,
                SensorRecord.ambient_light_lux.isnot(None),
            )
            .order_by(SensorRecord.created_at.desc())
            .first()
        )
        latest_vision = (
            db.query(SensorRecord)
            .filter(
                session_filter,
                SensorRecord.focus_score.isnot(None),
            )
            .order_by(SensorRecord.created_at.desc())
            .first()
        )

        ambient_light = (
            latest_light.ambient_light_lux
            if latest_light
            else 0
        )
        person_present = (
            latest_vision.person_present
            if latest_vision and latest_vision.person_present is not None
            else False
        )
        head_down = (
            latest_vision.head_down
            if latest_vision and latest_vision.head_down is not None
            else False
        )

        if not session:
            return APIResponse(
                code=0,
                data=StudyStatus(
                    state="idle",
                    durationSec=0,
                    ambientLightLux=ambient_light,
                    personPresent=person_present,
                    headDown=head_down,
                    suggestion="",
                ),
                message="ok",
            )

        # 3. 计算已学时长（秒）
        start_time = session.start_time
        if start_time.tzinfo is None:
            start_time = start_time.replace(tzinfo=timezone.utc)
        duration_sec = int((utcnow() - start_time).total_seconds())

        # 4. 拼装状态数据
        # 5. 生成建议文字
        suggestion = ""
        if ambient_light > 0 and ambient_light < 300:
            suggestion = "光线略暗，已自动补光"
        elif head_down:
            suggestion = "请注意保持正确坐姿"

        return APIResponse(
            code=0,
            data=StudyStatus(
                state=session.state,
                durationSec=duration_sec,
                ambientLightLux=ambient_light,
                personPresent=person_present,
                headDown=head_down,
                suggestion=suggestion
            ),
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


@router.post("/state", response_model=APIResponse[dict])
def update_study_state(
    state: StudyState = Query(...),
    db: Session = Depends(get_db)
):
    """更新学习状态。"""
    try:
        # 1. 查找进行中的会话
        session = get_active_session(db)
        if not session:
            raise HTTPException(
                status_code=get_http_status(ErrorCode.SESSION_NOT_FOUND),
                detail=error_response(
                    ErrorCode.SESSION_NOT_FOUND,
                    "当前没有进行中的学习会话"
                ).model_dump()
            )

        # 2. 更新 state 字段
        session.state = state.value
        session.updated_at = utcnow()
        db.commit()

        # 3. 如果 state 变更触发了灯光变化，一并执行
        if state == StudyState.RELAX:
            control_light(db, LightMode.RELAX_BREATH.value, 120, "切换到放松模式", session.id)
        elif state == StudyState.NIGHT:
            control_light(db, LightMode.NIGHT_WARM.value, 80, "切换到夜间模式", session.id)
        elif state == StudyState.FOCUS:
            control_light(db, LightMode.FOCUS_WHITE.value, 180, "切换到专注模式", session.id)
        elif state == StudyState.AWAY:
            control_light(db, LightMode.ECO_DIM.value, 0, "用户离开，进入节能模式", session.id)
        elif state == StudyState.REST_REMIND:
            control_light(db, LightMode.RELAX_BREATH.value, 100, "休息提醒", session.id)
        elif state == StudyState.POSTURE_WARN:
            control_light(db, LightMode.ALERT_BLINK.value, 255, "姿势提醒", session.id)

        return APIResponse(
            code=0,
            data={"state": state.value},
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


@router.get("/session/{session_id}", response_model=APIResponse[StudySessionDetail])
def get_session_detail(session_id: int, db: Session = Depends(get_db)):
    """获取学习会话详情。"""
    session = db.query(StudySession).filter_by(id=session_id).first()

    if not session:
        return APIResponse(
            code=ErrorCode.SESSION_NOT_FOUND,
            data={},
            message="学习会话不存在"
        )

    return APIResponse(
        code=0,
        data=StudySessionDetail(
            sessionId=session.id,
            startTime=to_beijing_str(session.start_time),
            endTime=to_beijing_str(session.end_time) if session.end_time else None,
            durationMin=session.duration_min,
            state=session.state,
            summary=session.summary,
            createdAt=to_beijing_str(session.created_at)
        ),
        message="ok"
    )


@router.get("/sessions", response_model=APIResponse[list[StudySessionList]])
def list_sessions(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db)
):
    """获取学习会话列表。"""
    offset = (page - 1) * limit
    sessions = db.query(StudySession).order_by(
        StudySession.start_time.desc()
    ).offset(offset).limit(limit).all()

    result = []
    for session in sessions:
        result.append(StudySessionList(
            sessionId=session.id,
            startTime=to_beijing_str(session.start_time),
            endTime=to_beijing_str(session.end_time) if session.end_time else None,
            durationMin=session.duration_min,
            state=session.state,
            createdAt=to_beijing_str(session.created_at)
        ))

    return APIResponse(
        code=0,
        data=result,
        message="ok"
    )
