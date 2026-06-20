"""API contract tests — 冻结视觉上报与灯光状态数据格式。

验证:
  1. VisionData 恰好 4 字段，禁止额外字段，边界校验
  2. LightStatus 恰好 4 字段，mode/effect 枚举锁定
  3. 接口级：POST /api/sensor/vision 成功/失败场景
  4. 接口级：GET /api/light/status data 结构
  5. AI fallback 后 LightStatus 契约仍有效
"""

import pytest
from pydantic import ValidationError

from app.schemas.sensor import VisionData
from app.schemas.light import LightStatus
from app.schemas.enums import LightMode, LightEffect


# ==================== VisionData Schema Tests ====================

class TestVisionDataContract:
    """VisionData — 冻结契约：恰好 4 字段，禁止额外字段。"""

    def test_exact_four_fields(self):
        data = VisionData(
            userPresent=True,
            headDown=False,
            headDownDuration=0,
            focusScore=85,
        )
        assert data.model_dump() == {
            "userPresent": True,
            "headDown": False,
            "headDownDuration": 0,
            "focusScore": 85,
        }

    def test_focus_score_required(self):
        with pytest.raises(ValidationError):
            VisionData(
                userPresent=True,
                headDown=False,
                headDownDuration=0,
            )

    def test_head_down_duration_required(self):
        with pytest.raises(ValidationError):
            VisionData(
                userPresent=True,
                headDown=False,
                focusScore=85,
            )

    def test_rejects_extra_fields(self):
        with pytest.raises(ValidationError):
            VisionData(
                userPresent=True,
                headDown=False,
                headDownDuration=0,
                focusScore=85,
                timestamp="2026-06-19 10:00:00",
            )

    def test_rejects_device_id(self):
        with pytest.raises(ValidationError):
            VisionData(
                userPresent=True,
                headDown=False,
                headDownDuration=0,
                focusScore=85,
                deviceId="xg_lamp_001",
            )

    def test_focus_score_boundary_min(self):
        data = VisionData(userPresent=True, headDown=False, headDownDuration=0, focusScore=0)
        assert data.focusScore == 0

    def test_focus_score_boundary_max(self):
        data = VisionData(userPresent=True, headDown=False, headDownDuration=0, focusScore=100)
        assert data.focusScore == 100

    def test_focus_score_rejects_negative(self):
        with pytest.raises(ValidationError):
            VisionData(userPresent=True, headDown=False, headDownDuration=0, focusScore=-1)

    def test_focus_score_rejects_over_100(self):
        with pytest.raises(ValidationError):
            VisionData(userPresent=True, headDown=False, headDownDuration=0, focusScore=101)

    def test_head_down_duration_rejects_negative(self):
        with pytest.raises(ValidationError):
            VisionData(userPresent=True, headDown=False, headDownDuration=-1, focusScore=85)

    def test_user_present_required(self):
        with pytest.raises(ValidationError):
            VisionData(headDown=False, headDownDuration=0, focusScore=85)

    def test_head_down_required(self):
        with pytest.raises(ValidationError):
            VisionData(userPresent=True, headDownDuration=0, focusScore=85)


# ==================== LightStatus Schema Tests ====================

class TestLightStatusContract:
    """LightStatus — 冻结契约：data 恰好 4 字段，mode/effect 枚举锁定。"""

    VALID_MODES = [
        "focus_white",
        "night_warm",
        "eye_care",
        "relax_breath",
        "alert_blink",
        "eco_dim",
    ]

    INVALID_MODES = ["focus", "relax", "supplement", "remind", "eco", "night"]

    VALID_EFFECTS = ["stable", "breathing", "blink"]

    @pytest.mark.parametrize("mode", VALID_MODES)
    def test_accepts_valid_mode(self, mode):
        data = LightStatus(mode=mode, brightness=180, color="#ffffff", effect="stable")
        assert data.model_dump()["mode"] == mode

    @pytest.mark.parametrize("mode", INVALID_MODES)
    def test_rejects_invalid_mode(self, mode):
        with pytest.raises(ValidationError):
            LightStatus(mode=mode, brightness=180, color="#ffffff", effect="stable")

    @pytest.mark.parametrize("effect", VALID_EFFECTS)
    def test_accepts_valid_effect(self, effect):
        data = LightStatus(mode="focus_white", brightness=180, color="#ffffff", effect=effect)
        assert data.model_dump()["effect"] == effect

    def test_rejects_invalid_effect(self):
        with pytest.raises(ValidationError):
            LightStatus(mode="focus_white", brightness=180, color="#ffffff", effect="flash")

    def test_exact_four_fields(self):
        data = LightStatus(mode="focus_white", brightness=180, color="#ffffff", effect="stable")
        dumped = data.model_dump()
        assert set(dumped.keys()) == {"mode", "brightness", "color", "effect"}

    def test_rejects_extra_field(self):
        with pytest.raises(ValidationError):
            LightStatus(mode="focus_white", brightness=180, color="#ffffff", effect="stable", extra="nope")

    def test_brightness_rejects_negative(self):
        with pytest.raises(ValidationError):
            LightStatus(mode="focus_white", brightness=-1, color="#ffffff", effect="stable")

    def test_brightness_rejects_over_255(self):
        with pytest.raises(ValidationError):
            LightStatus(mode="focus_white", brightness=256, color="#ffffff", effect="stable")

    def test_color_rejects_non_hex(self):
        with pytest.raises(ValidationError):
            LightStatus(mode="focus_white", brightness=180, color="white", effect="stable")

    def test_color_accepts_hex(self):
        data = LightStatus(mode="focus_white", brightness=180, color="#ff00AA", effect="stable")
        assert data.color == "#ff00AA"


# ==================== API Endpoint Tests ====================

class TestVisionEndpoint:
    """POST /api/sensor/vision — 冻结契约接口测试。"""

    def test_valid_vision_accepted(self, client):
        response = client.post(
            "/api/sensor/vision",
            json={
                "userPresent": True,
                "headDown": False,
                "headDownDuration": 0,
                "focusScore": 85,
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert body["code"] == 0
        assert "recordId" in body["data"]

    def test_extra_field_rejected_422(self, client):
        response = client.post(
            "/api/sensor/vision",
            json={
                "userPresent": True,
                "headDown": False,
                "headDownDuration": 0,
                "focusScore": 85,
                "timestamp": "2026-06-19 10:00:00",
            },
        )
        assert response.status_code == 422

    def test_missing_field_rejected_422(self, client):
        response = client.post(
            "/api/sensor/vision",
            json={
                "userPresent": True,
                "headDown": False,
                "headDownDuration": 0,
            },
        )
        assert response.status_code == 422

    def test_focus_score_out_of_range_rejected_422(self, client):
        response = client.post(
            "/api/sensor/vision",
            json={
                "userPresent": True,
                "headDown": False,
                "headDownDuration": 0,
                "focusScore": 101,
            },
        )
        assert response.status_code == 422

    def test_vision_data_persisted(self, client):
        response = client.post(
            "/api/sensor/vision",
            json={
                "userPresent": True,
                "headDown": True,
                "headDownDuration": 5,
                "focusScore": 90,
            },
        )
        assert response.status_code == 200
        record_id = response.json()["data"]["recordId"]

        # Verify via /records
        records_resp = client.get("/api/sensor/records?limit=1")
        assert records_resp.status_code == 200
        records = records_resp.json()["data"]
        latest = records[0]
        assert latest["personPresent"] is True
        assert latest["headDown"] is True
        assert latest["headDownDuration"] == 5
        assert latest["focusScore"] == 90


class TestLightStatusEndpoint:
    """GET /api/light/status — 冻结契约接口测试。"""

    def test_data_has_exact_four_fields(self, client):
        response = client.get("/api/light/status")
        assert response.status_code == 200
        body = response.json()
        assert body["code"] == 0
        data = body["data"]
        assert set(data.keys()) == {"mode", "brightness", "color", "effect"}

    def test_mode_is_valid_enum_value(self, client):
        valid = {"focus_white", "night_warm", "eye_care", "relax_breath", "alert_blink", "eco_dim"}
        response = client.get("/api/light/status")
        assert response.json()["data"]["mode"] in valid

    def test_brightness_in_range(self, client):
        response = client.get("/api/light/status")
        brightness = response.json()["data"]["brightness"]
        assert 0 <= brightness <= 255

    def test_color_is_hex(self, client):
        import re
        response = client.get("/api/light/status")
        color = response.json()["data"]["color"]
        assert re.match(r"^#[0-9a-fA-F]{6}$", color)


# ==================== AI ↔ Light Contract Tests ====================

class TestAILightContract:
    """AI 对话产生的灯光模式必须兼容 LightStatus 契约。"""

    def test_tired_fallback_keeps_light_status_valid(self, client):
        ai_response = client.post(
            "/api/ai/chat",
            json={"message": "我有点累"},
        )

        assert ai_response.status_code == 200
        ai_data = ai_response.json()["data"]
        assert ai_data["state"] == "relax"
        assert ai_data["lightMode"] == "relax_breath"
        assert ai_data["brightness"] == 120

        status_response = client.get("/api/light/status")
        assert status_response.status_code == 200
        assert status_response.json()["data"] == {
            "mode": "relax_breath",
            "brightness": 120,
            "color": "#ffffff",
            "effect": "breathing",
        }

    def test_head_down_fallback_uses_alert_blink(self):
        """低头上下文 fallback 产生 alert_blink 模式。"""
        import sys
        sys.path.insert(0, "..")
        import os as _os
        _abspath = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "ai-agent"))
        if _abspath not in sys.path:
            sys.path.insert(0, _abspath)

        from ai_agent import fallback_response

        result = fallback_response(
            "继续学习",
            context={"headDownAlert": True},
        )

        assert result["lightMode"] == "alert_blink"
        assert result["state"] == "remind"
