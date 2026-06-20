"""
Phase 6: Algorithm—Backend E2E Smoke Test

Runs complete integration sequence without camera or OpenCV.
Backend must be running at http://127.0.0.1:8000 with LLM_API_KEY="" (fallback mode).

Usage:
    cd ai-agent
    python tests/test_integration_agent.py
"""

__test__ = False

import sys
import os
import httpx

BASE = os.environ.get("BACKEND_URL", "http://127.0.0.1:8000")
TIMEOUT = 10
session_id = None


def req(method, path, body=None):
    """Unified HTTP helper. Returns response data, or raises on error."""
    url = f"{BASE}{path}"
    resp = httpx.request(method, url, json=body, timeout=TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != 0:
        raise RuntimeError(f"code={data.get('code')}: {data.get('message')}")
    return data.get("data")


passed = 0
failed = 0


def check(n, desc, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"[PASS] {n}: {desc}")
    else:
        failed += 1
        print(f"[FAIL] {n}: {desc}  {detail}")
        raise SystemExit(1)


try:
    # 0 — Health
    h = req("GET", "/api/report/health")
    check(0, "健康检查",
          h["status"] == "ok" and h["database"] == "connected" and not h["activeSession"],
          h)

    # 1 — Start
    d = req("POST", "/api/study/start")
    session_id = d["sessionId"]
    check(1, "开始学习", d["state"] == "focus", d)

    # 2 — Normal vision
    req("POST", "/api/sensor/vision", {"userPresent": True, "headDown": False, "headDownDuration": 0, "focusScore": 85})
    check(2, "上报正常在座", True)

    # 3 — Low light
    req("POST", "/api/sensor/light", {"deviceId": "xg_lamp_001", "ambientLight": 200})
    check(3, "上报环境光 200 lux", True)

    # 4 — Verify eye_care
    light = req("GET", "/api/light/status")
    check(4, "验证护眼补光",
          light["mode"] == "eye_care" and light["brightness"] == 220,
          light)

    # 5 — Head-down
    req("POST", "/api/sensor/vision", {"userPresent": True, "headDown": True, "headDownDuration": 12, "focusScore": 60})
    check(5, "上报低头 12 秒", True)

    # 6 — Verify alert
    s = req("GET", "/api/study/status")
    light = req("GET", "/api/light/status")
    check(6, "验证低头提醒",
          s["state"] == "posture_warn" and light["mode"] == "alert_blink",
          f"state={s['state']} light={light['mode']}")

    # 7 — Recovery
    req("POST", "/api/sensor/vision", {"userPresent": True, "headDown": False, "headDownDuration": 0, "focusScore": 85})
    s = req("GET", "/api/study/status")
    check(7, "恢复正常坐姿 + 状态恢复",
          s["state"] == "focus", f"state={s['state']}")

    # 8 — AI chat
    ai = req("POST", "/api/ai/chat", {"message": "我有点累", "sessionId": session_id})
    check(8, "AI 对话：我有点累",
          ai["state"] == "relax" and ai["lightMode"] == "relax_breath",
          ai)

    # 9 — Verify AI applied
    light = req("GET", "/api/light/status")
    s = req("GET", "/api/study/status")
    check(9, "验证 AI 放松模式 + 状态闭环",
          light["mode"] == "relax_breath" and s["state"] == "relax",
          f"light={light['mode']} state={s['state']}")

    # 10 — Heartbeat: normal vision should NOT overwrite AI's relax state
    req("POST", "/api/sensor/vision", {"userPresent": True, "headDown": False, "headDownDuration": 0, "focusScore": 85})
    s = req("GET", "/api/study/status")
    check(10, "AI relax 不被正常心跳覆盖",
          s["state"] == "relax", f"state={s['state']}")

    # 11 — Away
    req("POST", "/api/sensor/vision", {"userPresent": False, "headDown": False, "headDownDuration": 0, "focusScore": 0})
    check(11, "上报离座", True)

    # 12 — Verify away priority
    s = req("GET", "/api/study/status")
    light = req("GET", "/api/light/status")
    check(12, "验证离座最终优先",
          s["state"] == "away" and light["mode"] == "eco_dim" and light["brightness"] == 0,
          f"state={s['state']} light={light['mode']}")

    print(f"\n[PASS] {passed}/{passed + failed} 联调步骤通过")

finally:
    if session_id is not None:
        try:
            req("POST", "/api/study/end")
            print("[PASS] 学习会话已清理")
        except Exception as e:
            print(f"[FAIL] 清理会话失败: {e}")
            raise SystemExit(1)
