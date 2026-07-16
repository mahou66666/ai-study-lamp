"""灯光状态管理服务。

内存中保存一份当前状态（供快速读取），
同时每次变更写数据库（供历史追溯）。
"""

from app.models.study import LightControlLog
from sqlalchemy.orm import Session
from app.utils.timeutil import utcnow


MODE_DEFAULT_COLORS = {
    "focus_white": "#ffffff",
    "night_warm": "#ff9933",
    "eye_care": "#b8d8ff",
    "relax_breath": "#4488ff",
    "alert_blink": "#ff4444",
    "eco_dim": "#ffffff",
}


def default_color_for_mode(mode: str | None) -> str:
    return MODE_DEFAULT_COLORS.get(mode or "", "#ffffff")


class LightService:
    """灯光状态管理。"""

    def __init__(self):
        self._current = {
            "mode": "focus_white",
            "brightness": 180,
            "color": "#ffffff",
            "effect": "stable"
        }
        self._current_source = "rule"

    def get_status(self) -> dict:
        """获取当前灯光状态。"""
        return dict(self._current)

    def get_source(self) -> str:
        return self._current_source

    def apply(
        self,
        mode: str | None,
        brightness: int | None,
        color: str | None,
        effect: str | None,
        source: str,
        reason: str | None,
        db: Session,
        session_id: int | None = None
    ) -> dict:
        """应用灯光状态变更。"""
        if mode is not None:
            self._current["mode"] = mode
        if brightness is not None:
            self._current["brightness"] = brightness
        if color is not None:
            self._current["color"] = color
        if effect is not None:
            self._current["effect"] = effect
        self._current_source = source

        log = LightControlLog(
            session_id=session_id,
            mode=self._current["mode"],
            brightness=self._current["brightness"],
            color=self._current["color"],
            effect=self._current["effect"],
            source=source,
            trigger_reason=reason,
            created_at=utcnow(),
        )
        db.add(log)
        db.commit()
        db.refresh(log)

        return {**self._current, "logId": log.id}


# 模块级单例，各路由通过 Depends 获取
light_service = LightService()
