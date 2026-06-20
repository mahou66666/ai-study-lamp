"""枚举定义 - Pydantic 和 ORM 共用。"""

from enum import Enum


class StudyState(str, Enum):
    """学习状态枚举。"""
    IDLE = "idle"
    FOCUS = "focus"
    NIGHT = "night"
    RELAX = "relax"
    POSTURE_WARN = "posture_warn"
    AWAY = "away"
    REST_REMIND = "rest_remind"


class LightMode(str, Enum):
    """灯光模式枚举。"""
    FOCUS_WHITE = "focus_white"
    NIGHT_WARM = "night_warm"
    EYE_CARE = "eye_care"
    RELAX_BREATH = "relax_breath"
    ALERT_BLINK = "alert_blink"
    ECO_DIM = "eco_dim"


class LightEffect(str, Enum):
    """灯光效果枚举。"""
    STABLE = "stable"
    BLINK = "blink"
    BREATHING = "breathing"


class ControlSource(str, Enum):
    """控制来源枚举。"""
    RULE = "rule"
    AI = "ai"
    MANUAL = "manual"