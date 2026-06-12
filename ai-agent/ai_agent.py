"""
AI Agent — LLM-based learning companion (canonical implementation).

Handles:
  1. Understanding user subjective state via natural language
  2. Generating personalized study advice with context awareness
  3. Recommending and controlling light modes via backend API
  4. Producing learning report summaries
  5. Multi-turn conversation memory

This is the SINGLE source of truth for AI Agent logic.
Both standalone CLI mode and backend API use this module.
"""

import json
import os
import time
import httpx

from config import LLM_API_KEY, LLM_API_BASE, LLM_MODEL, BACKEND_URL

# --------------- Prompt Management ---------------

def load_system_prompt() -> str:
    prompt_path = os.path.join(os.path.dirname(__file__), "prompts", "system_prompt.txt")
    if os.path.exists(prompt_path):
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()
    return _default_prompt()


def _default_prompt() -> str:
    return """你是一个名叫"心光"的学习陪伴助手，专门帮助大学生在宿舍中更好地学习。

你的职责：
1. 理解用户的主观状态（如疲惫、烦躁、难以专注）
2. 生成简短、可执行的学习建议（不超过3句话）
3. 推荐合适的灯光模式
4. 解释当前学习状态

灯光模式：
- focus_white: 专注白光，适合集中学习
- night_warm: 低亮暖白光，适合夜间不打扰室友
- warm_breathing: 暖色呼吸灯，适合短暂休息
- blink_reminder: 轻微闪烁提醒
- eco_dim: 降低亮度或关闭

规则：
- 每次回复都通过 set_light_mode 函数设置灯光
- 建议要简短，2-3句话即可
- 保持积极鼓励但不过于亢奋的语气
- 用中文回复"""


REPORT_SUMMARY_PROMPT = """你是一个学习分析助手。根据以下学习数据，用2-3句话总结本次学习情况，用中文，语气温暖鼓励。

学习时长：{duration} 分钟
低头提醒：{head_down} 次
环境偏暗：{low_light} 次
离座次数：{away} 次

请生成简短总结："""


# --------------- Shared Fallback Logic ---------------

FALLBACK_RULES = [
    (["累", "疲惫", "休息", "困"], {
        "state": "relax", "lightMode": "warm_breathing", "brightness": 120,
        "suggestion": "听起来你现在有些疲惫，建议休息3分钟。灯光已切换为暖色放松模式，做一次深呼吸再继续吧。",
    }),
    (["烦", "躁", "学不进去", "不想学"], {
        "state": "relax", "lightMode": "warm_breathing", "brightness": 100,
        "suggestion": "这种时候硬撑反而效率低。先站起来活动一下，喝杯水，回来从一个小任务开始。",
    }),
    (["专注", "集中", "开始"], {
        "state": "focus", "lightMode": "focus_white", "brightness": 200,
        "suggestion": "已进入专注模式。设定一个小目标，完成后给自己一个小奖励吧。",
    }),
    (["夜间", "低亮", "暗一点", "室友", "晚上"], {
        "state": "night", "lightMode": "night_warm", "brightness": 80,
        "suggestion": "夜间模式已开启，低亮度暖光不会打扰室友。静心学习，早点休息。",
    }),
    (["亮", "补光"], {
        "state": "focus", "lightMode": "focus_white", "brightness": 220,
        "suggestion": "已提高亮度。保持合适距离，注意用眼卫生。",
    }),
]


def fallback_response(user_message: str, context: dict | None = None) -> dict:
    """Rule-based response when LLM is unavailable. Shared by all callers."""
    msg = user_message.strip()

    # Check context first
    if context:
        if context.get("headDownAlert"):
            return {
                "state": "remind", "lightMode": "blink_reminder", "brightness": 180,
                "suggestion": "注意到你已经低头好一会儿了，抬抬头放松一下颈椎吧。",
            }
        if context.get("studyDuration", 0) >= 45:
            return {
                "state": "rest", "lightMode": "warm_breathing", "brightness": 120,
                "suggestion": f"你已经连续学习 {context['studyDuration']} 分钟了，建议休息5分钟。",
            }
        if context.get("ambientLight", 500) < 300:
            return {
                "state": "focus", "lightMode": "focus_white", "brightness": 220,
                "suggestion": "桌面光线偏暗，已自动补光。注意保护眼睛哦。",
            }

    for keywords, response in FALLBACK_RULES:
        if any(w in msg for w in keywords):
            return dict(response)

    # Default
    return {
        "state": "focus", "lightMode": "focus_white", "brightness": 180,
        "suggestion": "我在这里陪着你。告诉我你的状态，比如'我有点累'、'帮我专注'、'我想休息一下'。",
    }


# --------------- Tool Definitions ---------------

LIGHT_CONTROL_TOOL = {
    "type": "function",
    "function": {
        "name": "set_light_mode",
        "description": "控制学习台灯的灯光模式和亮度",
        "parameters": {
            "type": "object",
            "properties": {
                "state": {
                    "type": "string",
                    "enum": ["focus", "night", "relax", "remind", "rest", "idle"],
                    "description": "用户当前的学习状态",
                },
                "lightMode": {
                    "type": "string",
                    "enum": ["focus_white", "night_warm", "warm_breathing", "blink_reminder", "eco_dim"],
                    "description": "推荐的灯光模式",
                },
                "brightness": {
                    "type": "integer", "minimum": 0, "maximum": 255,
                    "description": "灯光亮度值 (0=关, 255=最亮)",
                },
                "suggestion": {
                    "type": "string",
                    "description": "给用户的学习建议（中文，2-3句话，简短可执行）",
                },
            },
            "required": ["state", "lightMode", "brightness", "suggestion"],
        },
    },
}


# --------------- Main AI Agent Class ---------------

class AIAgent:
    """AI learning companion agent.

    Uses LLM with tool calling when API key is available,
    falls back to keyword-based rules otherwise.

    Features:
      - Multi-turn conversation memory (per session)
      - Context-aware responses (study duration, light level, etc.)
      - Automatic light control via backend API
      - Report summary generation
    """

    def __init__(self, api_key: str = "", api_base: str = "", model: str = ""):
        self.api_key = api_key or LLM_API_KEY
        self.api_base = api_base or LLM_API_BASE
        self.model = model or LLM_MODEL
        self.system_prompt = load_system_prompt()

        # Session memory: session_id -> list of {role, content}
        self._sessions: dict[str, list[dict]] = {}
        self.MAX_HISTORY = 10

    # ---- Conversation Memory ----

    def _get_history(self, session_id: str) -> list[dict]:
        if session_id not in self._sessions:
            self._sessions[session_id] = []
        return self._sessions[session_id]

    def _add_to_history(self, session_id: str, role: str, content: str):
        history = self._get_history(session_id)
        history.append({"role": role, "content": content})
        if len(history) > self.MAX_HISTORY:
            history.pop(0)

    def clear_history(self, session_id: str):
        self._sessions.pop(session_id, None)

    # ---- Main Chat Interface ----

    async def chat(
        self,
        user_message: str,
        context: dict | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Process user message and return AI response.

        Args:
            user_message: User's natural language input
            context: Current state {studyDuration, ambientLight, userPresent, headDownAlert, focusScore}
            session_id: Optional session ID for multi-turn memory

        Returns:
            dict with state, lightMode, brightness, suggestion
        """
        # Use LLM if API key is configured
        if self.api_key:
            try:
                return await self._call_llm(user_message, context, session_id)
            except Exception as e:
                print(f"LLM call failed: {e}, falling back to rules")
                return fallback_response(user_message, context)

        return fallback_response(user_message, context)

    # ---- LLM Integration ----

    async def _call_llm(
        self,
        user_message: str,
        context: dict | None,
        session_id: str | None,
    ) -> dict:
        messages = [{"role": "system", "content": self.system_prompt}]

        # Add conversation history for this session
        if session_id:
            history = self._get_history(session_id)
            messages.extend(history[-self.MAX_HISTORY:])

        # Build context-aware user message
        user_content = self._build_context_message(user_message, context)
        messages.append({"role": "user", "content": user_content})

        async with httpx.AsyncClient(timeout=30) as client:
            # One retry on failure
            for attempt in range(2):
                try:
                    response = await client.post(
                        f"{self.api_base}/chat/completions",
                        headers={
                            "Authorization": f"Bearer {self.api_key}",
                            "Content-Type": "application/json",
                        },
                        json={
                            "model": self.model,
                            "messages": messages,
                            "tools": [LIGHT_CONTROL_TOOL],
                            "tool_choice": {
                                "type": "function",
                                "function": {"name": "set_light_mode"},
                            },
                            "temperature": 0.7,
                            "max_tokens": 300,
                        },
                    )
                    data = response.json()

                    if "error" in data:
                        raise RuntimeError(data["error"].get("message", "API error"))

                    tool_call = data["choices"][0]["message"]["tool_calls"][0]
                    result = json.loads(tool_call["function"]["arguments"])

                    # Store in conversation history
                    if session_id:
                        self._add_to_history(session_id, "user", user_message)
                        self._add_to_history(
                            session_id, "assistant", result.get("suggestion", "")
                        )

                    # Execute light control
                    await self._control_light(result)

                    return result
                except (httpx.ReadTimeout, httpx.ConnectError):
                    if attempt == 1:
                        raise
                    await httpx.AsyncClient().get(f"{self.api_base}/models")  # quick health check via different call
                except Exception:
                    if attempt == 1:
                        raise
                    time.sleep(1)  # brief delay before retry

    def _build_context_message(self, user_message: str, context: dict | None) -> str:
        if not context:
            return user_message

        parts = []
        if "studyDuration" in context and context["studyDuration"]:
            parts.append(f"已连续学习 {context['studyDuration']} 分钟")
        if "ambientLight" in context and context["ambientLight"]:
            parts.append(f"桌面光照 {context['ambientLight']} lux")
        if "focusScore" in context and context["focusScore"] is not None:
            parts.append(f"专注度评分 {context['focusScore']}/100")
        if context.get("headDownAlert"):
            parts.append("用户低头时间较长，需要提醒")
        if context.get("userPresent") is False:
            parts.append("用户当前不在书桌前")

        if parts:
            return f"[系统状态: {'; '.join(parts)}]\n\n用户说: {user_message}"
        return user_message

    async def _control_light(self, ai_result: dict):
        """Call backend API to execute AI-recommended light mode."""
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                await client.post(
                    f"{BACKEND_URL}/api/light/control",
                    json={
                        "mode": ai_result.get("state", "focus"),
                        "color": "warm" if "night" in ai_result.get("lightMode", "") else "white",
                        "brightness": ai_result.get("brightness", 180),
                        "effect": "breathing" if "breathing" in ai_result.get("lightMode", "") else "stable",
                        "source": "ai",
                        "reason": ai_result.get("suggestion", ""),
                    },
                )
        except Exception:
            pass

    # ---- Report Summary Generation ----

    async def generate_report_summary(self, session_data: dict) -> str:
        """Generate a brief, encouraging summary of a completed study session.

        Args:
            session_data: {duration, headDownAlerts, lowLightEvents, awayEvents}
        """
        if self.api_key:
            try:
                return await self._llm_summary(session_data)
            except Exception:
                pass
        return self._fallback_summary(session_data)

    async def _llm_summary(self, data: dict) -> str:
        prompt = REPORT_SUMMARY_PROMPT.format(
            duration=data.get("duration", 0),
            head_down=data.get("headDownAlerts", 0),
            low_light=data.get("lowLightEvents", 0),
            away=data.get("awayEvents", 0),
        )
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                f"{self.api_base}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                    "max_tokens": 150,
                },
            )
            data = response.json()
            return data["choices"][0]["message"]["content"].strip()

    def _fallback_summary(self, data: dict) -> str:
        duration = data.get("duration", 0)
        head_down = data.get("headDownAlerts", 0)
        low_light = data.get("lowLightEvents", 0)

        parts = [f"本次学习 {duration} 分钟"]
        if head_down > 0:
            parts.append(f"有 {head_down} 次低头提醒")
        else:
            parts.append("坐姿保持良好")
        if low_light > 0:
            parts.append(f"环境光偏暗了 {low_light} 次，下次可以注意一下光线")
        parts.append("继续加油，每一步都算数！")

        return "，".join(parts)


# --------------- CLI Entry Point ---------------

if __name__ == "__main__":
    import asyncio

    async def main():
        agent = AIAgent()
        print("心光 AI Agent — 输入 'q' 退出\n")

        while True:
            user_input = input("你: ")
            if user_input.lower() == 'q':
                break
            result = await agent.chat(user_input)
            print(f"\n心光: {result['suggestion']}")
            print(f"  → 模式: {result['lightMode']}, 亮度: {result['brightness']}\n")

    asyncio.run(main())
