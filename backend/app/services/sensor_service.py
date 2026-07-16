"""传感器服务 - 传感器数据写入、快照拼装、规则引擎调用串联。"""

from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.models.study import SensorRecord, StudySession
from app.schemas.enums import StudyState
from app.services.rule_engine import RuleEngine, SensorSnapshot
from app.services.light_service import default_color_for_mode, light_service
from app.utils.timeutil import utcnow, to_utc


class SensorService:
    """传感器数据管理服务。"""

    def __init__(self):
        self._rule_engine = RuleEngine()

    def save_light_data(
        self,
        ambient_light: int,
        device_id: str,
        db: Session,
        timestamp: datetime | None = None,
        session_id: int | None = None
    ) -> SensorRecord:
        """保存光照传感器数据。"""
        created_at = timestamp or utcnow()

        record = SensorRecord(
            session_id=session_id,
            device_id=device_id,
            ambient_light_lux=ambient_light,
            created_at=created_at,
        )
        db.add(record)
        db.commit()
        db.refresh(record)

        return record

    def save_vision_data(
        self,
        user_present: bool,
        head_down: bool,
        head_down_duration: int,
        focus_score: int | None,
        db: Session,
        timestamp: datetime | None = None,
        session_id: int | None = None
    ) -> SensorRecord:
        """保存视觉传感器数据。"""
        created_at = timestamp or utcnow()

        record = SensorRecord(
            session_id=session_id,
            person_present=user_present,
            head_down=head_down,
            head_down_duration_s=head_down_duration,
            focus_score=focus_score,
            created_at=created_at,
        )
        db.add(record)
        db.commit()
        db.refresh(record)

        return record

    def save_offline_records(
        self,
        records: list[dict],
        device_id: str,
        db: Session
    ) -> int:
        """批量保存离线传感器记录。"""
        count = 0
        for record in records:
            timestamp = to_utc(datetime.strptime(record["timestamp"], "%Y-%m-%d %H:%M:%S"))

            sensor_record = SensorRecord(
                device_id=device_id,
                ambient_light_lux=record.get("ambientLight"),
                person_present=record.get("userPresent"),
                head_down=record.get("headDown"),
                head_down_duration_s=record.get("headDownDuration"),
                focus_score=record.get("focusScore"),
                created_at=timestamp,
                offline=True,
            )
            db.add(sensor_record)
            count += 1

        db.commit()
        return count

    def get_current_session_id(self, db: Session) -> int | None:
        """获取当前进行中的学习会话ID。"""
        session = db.query(StudySession).filter(
            StudySession.end_time.is_(None)
        ).order_by(StudySession.start_time.desc()).first()
        return session.id if session else None

    def get_latest_light_data(
        self,
        db: Session,
        session_id: int | None = None,
    ) -> int:
        """获取最近一次光照传感器数据。"""
        query = db.query(SensorRecord).filter(
            SensorRecord.ambient_light_lux.isnot(None)
        )
        if session_id is None:
            query = query.filter(SensorRecord.session_id.is_(None))
        else:
            query = query.filter(SensorRecord.session_id == session_id)
        record = query.order_by(SensorRecord.created_at.desc()).first()
        return record.ambient_light_lux if record else 500

    def build_snapshot(self, db: Session, session_id: int | None = None) -> SensorSnapshot:
        """构建传感器快照（用于规则引擎输入）。

        分别查询最新光照和视觉记录并合并，避免光照记录覆盖视觉状态。
        """
        light_query = db.query(SensorRecord).filter(
            SensorRecord.ambient_light_lux.isnot(None)
        )
        vision_query = db.query(SensorRecord).filter(
            SensorRecord.focus_score.isnot(None)
        )
        if session_id is None:
            light_query = light_query.filter(SensorRecord.session_id.is_(None))
            vision_query = vision_query.filter(SensorRecord.session_id.is_(None))
        else:
            light_query = light_query.filter(
                SensorRecord.session_id == session_id
            )
            vision_query = vision_query.filter(
                SensorRecord.session_id == session_id
            )
        latest_light = light_query.order_by(
            SensorRecord.created_at.desc()
        ).first()
        latest_vision = vision_query.order_by(
            SensorRecord.created_at.desc()
        ).first()

        # 计算学习时长
        study_duration = 0
        is_night_time = self._rule_engine.is_night_time()

        if session_id:
            session = db.query(StudySession).filter_by(id=session_id).first()
            if session and session.start_time and not session.end_time:
                start_time = session.start_time
                if start_time.tzinfo is None:
                    start_time = start_time.replace(tzinfo=timezone.utc)
                delta = utcnow() - start_time
                study_duration = int(delta.total_seconds() / 60)

        # 拼装快照：光照来自 light 记录，视觉来自 vision 记录
        snapshot = SensorSnapshot(
            ambient_light=(
                latest_light.ambient_light_lux
                if latest_light
                and latest_light.ambient_light_lux is not None
                else 500
            ),
            user_present=latest_vision.person_present if (latest_vision and latest_vision.person_present is not None) else True,
            head_down=latest_vision.head_down if (latest_vision and latest_vision.head_down is not None) else False,
            head_down_duration=latest_vision.head_down_duration_s if latest_vision else 0,
            study_duration=study_duration,
            is_night_time=is_night_time,
            focus_score=latest_vision.focus_score if latest_vision else None,
        )

        return snapshot

    def process_sensor_data(
        self,
        db: Session,
        session_id: int | None = None,
        is_vision_data: bool = False
    ) -> list[dict]:
        """处理传感器数据，执行规则引擎并返回动作列表。"""
        # 构建传感器快照（如果是视觉数据，需要补充光照数据）
        snapshot = self.build_snapshot(db, session_id)

        # 如果是视觉数据，确保有光照值
        if is_vision_data and snapshot.ambient_light == 500:
            snapshot.ambient_light = self.get_latest_light_data(db, session_id)

        # 执行规则引擎
        actions = self._rule_engine.evaluate(snapshot, session_id)

        # 条件恢复：仅从 away / posture_warn 复原到 focus，不覆盖 AI 设置的状态
        RECOVERABLE_STATES = {StudyState.AWAY.value, StudyState.POSTURE_WARN.value}
        if snapshot.user_present:
            has_state_change = any(a["type"] == "state_change" for a in actions)
            if not has_state_change and session_id:
                session = db.get(StudySession, session_id)
                if session and session.state in RECOVERABLE_STATES:
                    if (
                        snapshot.ambient_light
                        >= self._rule_engine.LOW_LIGHT_THRESHOLD
                    ):
                        actions.append({
                            "type": "light_control",
                            "mode": "focus_white",
                            "brightness": 180,
                            "effect": "stable",
                            "reason": "恢复在座，恢复专注灯光",
                        })
                    actions.append({
                        "type": "state_change",
                        "state": StudyState.FOCUS.value,
                    })

        # 执行灯光控制动作
        results = []
        for action in actions:
            if action["type"] == "light_control":
                if (
                    action["mode"] == "eye_care"
                    and light_service.get_source() in {"manual", "ai"}
                ):
                    results.append({
                        "type": "light_control_skipped",
                        "mode": action["mode"],
                        "reason": "manual_or_ai_light_has_priority",
                    })
                    continue
                self._execute_light_action(action, db, session_id)
                results.append({
                    "type": "light_control",
                    "mode": action["mode"],
                    "brightness": action["brightness"],
                    "reason": action["reason"],
                })
            elif action["type"] == "state_change":
                # 持久化状态到学习会话
                if session_id:
                    session = db.get(StudySession, session_id)
                    if session:
                        session.state = action["state"]
                        session.updated_at = utcnow()
                        db.commit()
                results.append({
                    "type": "state_change",
                    "state": action["state"],
                })
            elif action["type"] == "suggestion":
                results.append({
                    "type": "suggestion",
                    "message": action["message"],
                })

        return results

    def _execute_light_action(self, action: dict, db: Session, session_id: int | None):
        """执行灯光控制动作。"""
        mode = action.get("mode", "")
        brightness = action.get("brightness", 180)
        effect = action.get("effect", "stable")
        reason = action.get("reason", "")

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


# 模块级单例
sensor_service = SensorService()
