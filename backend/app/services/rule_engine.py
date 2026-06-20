"""
Rule Engine for high-frequency light and alert decisions.

AI handles language tasks; the rule engine handles real-time sensor→action logic.
This separation keeps latency low and avoids unnecessary LLM calls.
"""

from dataclasses import dataclass

from app.schemas.enums import StudyState, LightMode
from app.utils.timeutil import get_beijing_hour, utcnow


@dataclass
class SensorSnapshot:
    ambient_light: int = 500
    user_present: bool = True
    head_down: bool = False
    head_down_duration: int = 0
    study_duration: int = 0  # minutes
    is_night_time: bool = False
    focus_score: int | None = None


class RuleEngine:
    # Thresholds
    LOW_LIGHT_THRESHOLD = 300  # lux
    HEAD_DOWN_THRESHOLD = 10  # seconds (demo); 60-120 for real use
    STUDY_REST_THRESHOLD = 45  # minutes
    AWAY_THRESHOLD = 30  # seconds
    NIGHT_START_HOUR = 23
    NIGHT_END_HOUR = 6
    FOCUS_DROP_THRESHOLD = 120  # seconds of distraction before alert

    def __init__(self):
        self._last_rest_remind: dict[int, int] = {}  # session_id → 上次提醒时的 duration

    def evaluate(self, snapshot: SensorSnapshot, session_id: int | None = None) -> list[dict]:
        """Evaluate sensor snapshot and return list of actions to take."""
        actions = []

        # 1. Away detection (highest priority, 命中即返回)
        if not snapshot.user_present:
            actions.append({
                "type": "light_control",
                "mode": LightMode.ECO_DIM.value,
                "brightness": 0,
                "reason": "用户离座，进入节能模式",
            })
            actions.append({
                "type": "state_change",
                "state": StudyState.AWAY.value,
            })
            return actions  # Skip other checks when away

        # 规则按优先级从低到高执行，高优先级写最后（覆盖低优先级）
        # 优先级: away > posture_warn > rest_remind > eye_care

        # 2. Low light supplement (最低优先)
        if snapshot.ambient_light < self.LOW_LIGHT_THRESHOLD:
            actions.append({
                "type": "light_control",
                "mode": LightMode.EYE_CARE.value,
                "brightness": 220,
                "effect": "stable",
                "reason": f"环境光照{snapshot.ambient_light}lux，低于{self.LOW_LIGHT_THRESHOLD}lux，自动补光",
            })

        # 3. Study rest reminder
        if session_id and snapshot.study_duration > 0:
            last_remind = self._last_rest_remind.get(session_id, -60)
            if (snapshot.study_duration >= self.STUDY_REST_THRESHOLD
                and snapshot.study_duration - last_remind >= self.STUDY_REST_THRESHOLD):
                actions.append({
                    "type": "light_control",
                    "mode": LightMode.RELAX_BREATH.value,
                    "brightness": 100,
                    "effect": "breathing",
                    "reason": f"已连续学习{snapshot.study_duration}分钟，建议休息",
                })
                actions.append({
                    "type": "state_change",
                    "state": StudyState.REST_REMIND.value,
                })
                self._last_rest_remind[session_id] = snapshot.study_duration

        # 4. Head-down alert (高优先级，最后写覆盖低优先)
        if snapshot.head_down and snapshot.head_down_duration >= self.HEAD_DOWN_THRESHOLD:
            actions.append({
                "type": "light_control",
                "mode": LightMode.ALERT_BLINK.value,
                "brightness": 255,
                "effect": "blink",
                "reason": "低头过久提醒",
            })
            actions.append({
                "type": "state_change",
                "state": StudyState.POSTURE_WARN.value,
            })

        # 5. Night mode suggestion
        if snapshot.is_night_time:
            actions.append({
                "type": "suggestion",
                "message": "已进入夜间时段，建议切换到夜间低打扰模式",
            })

        return actions

    def is_night_time(self) -> bool:
        """Check if current hour falls in night range."""
        hour = get_beijing_hour(utcnow())
        return hour >= self.NIGHT_START_HOUR or hour < self.NIGHT_END_HOUR
