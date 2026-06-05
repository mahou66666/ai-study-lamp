"""
Rule Engine for high-frequency light and alert decisions.

AI handles language tasks; the rule engine handles real-time sensor→action logic.
This separation keeps latency low and avoids unnecessary LLM calls.
"""

from dataclasses import dataclass
from enum import Enum


class StudyState(str, Enum):
    IDLE = "idle"
    FOCUS = "focus"
    NIGHT = "night"
    RELAX = "relax"
    REMIND = "remind"
    AWAY = "away"
    REST = "rest"


class LightMode(str, Enum):
    FOCUS = "focus"
    NIGHT = "night"
    SUPPLEMENT = "supplement"
    RELAX = "relax"
    REMIND = "remind"
    ECO = "eco"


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

    def evaluate(self, snapshot: SensorSnapshot) -> list[dict]:
        """Evaluate sensor snapshot and return list of actions to take."""
        actions = []

        # 1. Away detection (highest priority)
        if not snapshot.user_present:
            actions.append({
                "type": "light_control",
                "mode": LightMode.ECO,
                "brightness": 0,
                "reason": "用户离座，进入节能模式",
            })
            actions.append({
                "type": "state_change",
                "state": StudyState.AWAY,
            })
            return actions  # Skip other checks when away

        # 2. Head-down alert
        if snapshot.head_down and snapshot.head_down_duration >= self.HEAD_DOWN_THRESHOLD:
            actions.append({
                "type": "light_control",
                "mode": LightMode.REMIND,
                "brightness": 180,
                "effect": "blink",
                "reason": "低头过久提醒",
            })
            actions.append({
                "type": "state_change",
                "state": StudyState.REMIND,
            })

        # 3. Study rest reminder
        if snapshot.study_duration > 0 and snapshot.study_duration % self.STUDY_REST_THRESHOLD == 0:
            actions.append({
                "type": "light_control",
                "mode": LightMode.RELAX,
                "brightness": 120,
                "effect": "warm_breathing",
                "reason": f"已连续学习 {snapshot.study_duration} 分钟，建议休息",
            })
            actions.append({
                "type": "state_change",
                "state": StudyState.REST,
            })

        # 4. Low light supplement
        if snapshot.ambient_light < self.LOW_LIGHT_THRESHOLD:
            actions.append({
                "type": "light_control",
                "mode": LightMode.SUPPLEMENT,
                "brightness": 220,
                "effect": "stable",
                "reason": f"桌面光照 {snapshot.ambient_light} lux，偏暗，自动补光",
            })

        # 5. Night mode suggestion
        if snapshot.is_night_time and snapshot.ambient_light > 0:
            actions.append({
                "type": "suggestion",
                "message": "已进入夜间时段，建议切换到夜间低打扰模式",
            })

        return actions

    def is_night_time(self) -> bool:
        """Check if current hour falls in night range."""
        from datetime import datetime
        hour = datetime.utcnow().hour + 8  # UTC+8 for China
        return hour >= self.NIGHT_START_HOUR or hour < self.NIGHT_END_HOUR
