"""Backend integration tests — 完整链路闭环。

覆盖: 学习会话 → 传感器入库 → 状态融合 → 规则引擎 → 状态持久化 → 灯光日志 → AI fallback → 报告。
"""

from datetime import timedelta
import pytest
from app.utils.timeutil import utcnow


# ==================== 学习会话 ====================

class TestStudySession:
    def test_start_study_success(self, client):
        resp = client.post("/api/study/start")
        assert resp.status_code == 200
        body = resp.json()
        assert body["code"] == 0
        assert body["data"]["state"] == "focus"
        assert body["data"]["sessionId"] > 0

        light = client.get("/api/light/status").json()["data"]
        assert light["mode"] == "focus_white"

        logs = client.get("/api/light/logs").json()["data"]
        rule_logs = [l for l in logs if l["source"] == "rule"]
        assert len(rule_logs) == 1
        assert rule_logs[0]["mode"] == "focus_white"

    def test_duplicate_start_returns_409(self, client):
        client.post("/api/study/start")
        resp = client.post("/api/study/start")
        assert resp.status_code == 409
        body = resp.json()
        assert body["code"] == 40901
        assert "学习会话已在进行中" in body["message"]

    def test_end_study_writes_duration(self, client, db_session):
        from app.models.study import StudySession

        resp = client.post("/api/study/start")
        session_id = resp.json()["data"]["sessionId"]

        # 用 db_session 直接改 start_time（与 client 共享同一 _engine）
        session = db_session.query(StudySession).filter_by(id=session_id).first()
        session.start_time = utcnow() - timedelta(seconds=61)
        db_session.commit()

        resp = client.post("/api/study/end")
        assert resp.status_code == 200
        body = resp.json()
        assert body["data"]["durationMin"] == 2
        db_session.expire_all()
        session = db_session.get(StudySession, session_id)
        assert session.end_time is not None
        assert session.duration_min == 2
        assert session.state == "idle"

        light = client.get("/api/light/status").json()["data"]
        assert light["mode"] == "eco_dim"
        assert light["brightness"] == 0

    def test_end_without_session_returns_404(self, client):
        resp = client.post("/api/study/end")
        assert resp.status_code == 404
        body = resp.json()
        assert "没有进行中" in body["message"]


# ==================== 传感器与规则引擎 ====================

class TestSensorAndRuleEngine:
    def test_light_sensor_upload_persisted(self, client, db_session):
        from app.models.study import SensorRecord

        resp = client.post("/api/sensor/light", json={
            "deviceId": "xg_lamp_001",
            "ambientLight": 500,
            "timestamp": "2026-06-20 10:00:00",
        })
        assert resp.status_code == 200
        assert resp.json()["data"]["recordId"] > 0

        # Verify DB directly
        record = db_session.query(SensorRecord).order_by(
            SensorRecord.created_at.desc()
        ).first()
        assert record.ambient_light_lux == 500
        assert record.person_present is None

    def test_vision_sensor_upload_associates_session(self, client, db_session):
        """Vision upload succeeds and automatically links the active session."""
        from app.models.study import SensorRecord

        start = client.post("/api/study/start")
        session_id = start.json()["data"]["sessionId"]

        resp = client.post("/api/sensor/vision", json={
            "userPresent": True, "headDown": False,
            "headDownDuration": 0, "focusScore": 85,
        })
        assert resp.status_code == 200
        record_id = resp.json()["data"]["recordId"]

        db_session.expire_all()
        record = db_session.get(SensorRecord, record_id)
        assert record.session_id == session_id
        assert record.focus_score == 85
        assert record.person_present is True

    def test_low_light_triggers_eye_care(self, client):
        client.post("/api/study/start")
        client.post("/api/sensor/vision", json={
            "userPresent": True, "headDown": False,
            "headDownDuration": 0, "focusScore": 90,
        })
        client.post("/api/sensor/light", json={
            "deviceId": "xg_lamp_001",
            "ambientLight": 200,
        })

        light = client.get("/api/light/status").json()["data"]
        assert light["mode"] == "eye_care"
        assert light["brightness"] == 220
        assert light["color"] == "#b8d8ff"

        study = client.get("/api/study/status").json()["data"]
        assert study["state"] == "focus"  # eye_care 无 state_change

    def test_head_down_triggers_alert_and_persists_state(self, client):
        client.post("/api/study/start")
        resp = client.post("/api/sensor/vision", json={
            "userPresent": True, "headDown": True,
            "headDownDuration": 12, "focusScore": 60,
        })
        assert resp.status_code == 200

        light = client.get("/api/light/status").json()["data"]
        assert light["mode"] == "alert_blink"
        assert light["brightness"] == 255
        assert light["effect"] == "blink"
        assert light["color"] == "#ff4444"

        study = client.get("/api/study/status").json()["data"]
        assert study["state"] == "posture_warn"

    def test_away_triggers_eco_and_persists_state(self, client):
        client.post("/api/study/start")
        resp = client.post("/api/sensor/vision", json={
            "userPresent": False, "headDown": False,
            "headDownDuration": 0, "focusScore": 0,
        })
        assert resp.status_code == 200

        light = client.get("/api/light/status").json()["data"]
        assert light["mode"] == "eco_dim"
        assert light["brightness"] == 0

        study = client.get("/api/study/status").json()["data"]
        assert study["state"] == "away"

    def test_head_down_has_priority_over_low_light(self, client):
        client.post("/api/study/start")
        client.post("/api/sensor/light", json={
            "deviceId": "xg_lamp_001", "ambientLight": 200,
        })
        client.post("/api/sensor/vision", json={
            "userPresent": True, "headDown": True,
            "headDownDuration": 12, "focusScore": 50,
        })

        light = client.get("/api/light/status").json()["data"]
        assert light["mode"] == "alert_blink"

    def test_status_fuses_latest_light_and_vision_streams(self, client):
        client.post("/api/study/start")
        client.post("/api/sensor/vision", json={
            "userPresent": True, "headDown": True,
            "headDownDuration": 12, "focusScore": 65,
        })
        client.post("/api/sensor/light", json={
            "deviceId": "xg_lamp_001", "ambientLight": 123,
        })

        status = client.get("/api/study/status").json()["data"]
        assert status["ambientLightLux"] == 123
        assert status["personPresent"] is True
        assert status["headDown"] is True

    def test_idle_sensor_uploads_do_not_override_manual_light(self, client):
        manual = {
            "mode": "relax_breath",
            "brightness": 100,
            "color": "#4488ff",
            "effect": "breathing",
            "source": "manual",
            "reason": "integration test",
        }
        client.post("/api/light/control", json=manual)

        light_upload = client.post("/api/sensor/light", json={
            "deviceId": "xg_lamp_001", "ambientLight": 5,
        })
        vision_upload = client.post("/api/sensor/vision", json={
            "userPresent": False, "headDown": False,
            "headDownDuration": 0, "focusScore": 0,
        })

        assert light_upload.json()["data"]["actions"] == []
        assert vision_upload.json()["data"]["actions"] == []
        light = client.get("/api/light/status").json()["data"]
        assert light["mode"] == "relax_breath"
        assert light["brightness"] == 100
        status = client.get("/api/study/status").json()["data"]
        assert status["state"] == "idle"
        assert status["ambientLightLux"] == 5
        assert status["personPresent"] is False

    def test_manual_light_survives_repeated_low_light_uploads(self, client):
        client.post("/api/study/start")
        client.post("/api/sensor/vision", json={
            "userPresent": True, "headDown": False,
            "headDownDuration": 0, "focusScore": 90,
        })
        client.post("/api/light/control", json={
            "mode": "night_warm",
            "brightness": 120,
            "color": "#ff9933",
            "effect": "stable",
            "source": "manual",
            "reason": "integration test",
        })

        for lux in (20, 21, 22):
            client.post("/api/sensor/light", json={
                "deviceId": "xg_lamp_001", "ambientLight": lux,
            })

        light = client.get("/api/light/status").json()["data"]
        assert light["mode"] == "night_warm"
        assert light["brightness"] == 120

    def test_new_session_does_not_reuse_idle_away_record(self, client):
        client.post("/api/sensor/vision", json={
            "userPresent": False, "headDown": False,
            "headDownDuration": 0, "focusScore": 0,
        })
        client.post("/api/study/start")
        client.post("/api/sensor/light", json={
            "deviceId": "xg_lamp_001", "ambientLight": 500,
        })

        status = client.get("/api/study/status").json()["data"]
        light = client.get("/api/light/status").json()["data"]
        assert status["state"] == "focus"
        assert light["mode"] == "focus_white"

    @pytest.mark.parametrize(
        ("lux", "expected_mode"),
        [(500, "focus_white"), (200, "eye_care")],
    )
    def test_recovery_restores_state_and_light(
        self,
        client,
        lux,
        expected_mode,
    ):
        client.post("/api/study/start")
        client.post("/api/sensor/light", json={
            "deviceId": "xg_lamp_001", "ambientLight": lux,
        })
        client.post("/api/sensor/vision", json={
            "userPresent": False, "headDown": False,
            "headDownDuration": 0, "focusScore": 0,
        })
        client.post("/api/sensor/vision", json={
            "userPresent": True, "headDown": False,
            "headDownDuration": 0, "focusScore": 90,
        })

        status = client.get("/api/study/status").json()["data"]
        light = client.get("/api/light/status").json()["data"]
        assert status["state"] == "focus"
        assert light["mode"] == expected_mode


# ==================== AI、灯光和日志 ====================

class TestAILightLogs:
    def test_ai_fallback_without_key(self, client, db_session):
        from app.models.study import AIAdviceLog

        resp = client.post("/api/ai/chat", json={"message": "我有点累"})
        assert resp.status_code == 200
        body = resp.json()
        advice_id = body["data"]["adviceId"]
        assert advice_id > 0
        assert len(body["data"]["suggestion"]) > 0
        assert body["data"]["state"] == "relax"

        db_session.expire_all()
        advice = db_session.get(AIAdviceLog, advice_id)
        assert advice is not None
        assert advice.light_mode == "relax_breath"
        assert advice.brightness == 120

        light = client.get("/api/light/status").json()["data"]
        assert light["color"] == "#4488ff"

    def test_ai_control_produces_one_log(self, client):
        start = client.post("/api/study/start")
        session_id = start.json()["data"]["sessionId"]

        client.post("/api/ai/chat", json={
            "message": "我有点累",
            "sessionId": session_id,
        })
        client.post("/api/sensor/light", json={
            "deviceId": "xg_lamp_001",
            "ambientLight": 20,
        })

        logs = client.get(f"/api/light/logs?session_id={session_id}").json()["data"]
        sources = [l["source"] for l in logs]
        assert sources.count("rule") == 1
        assert sources.count("ai") == 1
        light = client.get("/api/light/status").json()["data"]
        assert light["mode"] == "relax_breath"


    def test_invalid_session_id_still_blocks_safety_gate(self, client):
        """无效 sessionId 时回退活动会话，安全门仍生效。"""
        from app.models.study import StudySession

        start = client.post("/api/study/start")
        sid = start.json()["data"]["sessionId"]

        # 设置 away 状态
        client.post("/api/sensor/vision", json={
            "userPresent": False, "headDown": False,
            "headDownDuration": 0, "focusScore": 0,
        })
        light = client.get("/api/light/status").json()["data"]
        assert light["mode"] == "eco_dim"

        # 用不存在的 sessionId 调 AI — 应回退到活动会话并触发安全门
        resp = client.post("/api/ai/chat", json={
            "message": "帮我专注",
            "sessionId": 99999,
        })
        assert resp.status_code == 200

        # 灯光不应被覆盖
        light = client.get("/api/light/status").json()["data"]
        assert light["mode"] == "eco_dim"

    def test_invalid_session_id_log_associates_correctly(self, client, db_session):
        """无效 sessionId 回退后，日志关联正确的活动会话。"""
        from app.models.study import AIAdviceLog

        start = client.post("/api/study/start")
        sid = start.json()["data"]["sessionId"]

        resp = client.post("/api/ai/chat", json={
            "message": "我有点累",
            "sessionId": 88888,
        })
        advice_id = resp.json()["data"]["adviceId"]

        db_session.expire_all()
        log = db_session.get(AIAdviceLog, advice_id)
        assert log is not None
        assert log.session_id == sid  # 关联正确的活动会话，不是 88888


# ==================== 报告 ====================

class TestReport:
    def test_report_today_empty(self, client):
        resp = client.get("/api/report/today")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["totalDurationMin"] == 0
        assert data["sessionCount"] == 0
        assert data["headDownCount"] == 0
        assert data["lowLightCount"] == 0
        assert data["suggestions"] == []

    def test_report_health(self, client):
        resp = client.get("/api/report/health")
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["status"] == "ok"
        assert data["database"] == "connected"
        assert data["activeSession"] is False

    def test_report_health_with_active_session(self, client):
        client.post("/api/study/start")
        resp = client.get("/api/report/health")
        assert resp.json()["data"]["activeSession"] is True
