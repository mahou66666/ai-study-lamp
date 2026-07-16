"""
AI Agent — LLM-based learning companion (canonical implementation).

Handles:
  1. Understanding user subjective state via natural language
  2. Generating personalized study advice with context awareness
  3. Recommending light modes (backend executes the actual control)
  4. Producing learning report summaries
  5. Multi-turn conversation memory

This is the SINGLE source of truth for AI Agent logic.
Both standalone CLI mode and backend API use this module.
"""

import asyncio
import json
import os
import httpx

from config import LLM_API_KEY, LLM_API_BASE, LLM_MODEL, LLM_PROVIDER

# --------------- Valid Output Constants ---------------

VALID_STATES = {"focus", "night", "relax", "remind", "rest", "idle"}

VALID_LIGHT_MODES = {
    "focus_white", "night_warm", "eye_care",
    "relax_breath", "alert_blink", "eco_dim",
}


def validate_ai_result(result: object) -> dict:
    """Strictly validate AI output structure. Raises ValueError on any mismatch."""
    if not isinstance(result, dict):
        raise ValueError("AI result must be an object")

    required = {"state", "lightMode", "brightness", "suggestion"}
    if set(result.keys()) != required:
        raise ValueError(
            f"AI result fields must be exactly {sorted(required)}, "
            f"got {sorted(result.keys())}"
        )

    if result["state"] not in VALID_STATES:
        raise ValueError(f"Invalid AI state: {result['state']}")

    if result["lightMode"] not in VALID_LIGHT_MODES:
        raise ValueError(f"Invalid light mode: {result['lightMode']}")

    brightness = result["brightness"]
    if isinstance(brightness, bool) or not isinstance(brightness, int):
        raise ValueError("Brightness must be an integer")
    if not 0 <= brightness <= 255:
        raise ValueError(f"Brightness out of range: {brightness}")

    suggestion = result["suggestion"]
    if not isinstance(suggestion, str) or not suggestion.strip():
        raise ValueError("Suggestion must be a non-empty string")

    return dict(result)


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
1. 理解用户的主观状态（如疲惫、烦躁、焦虑、难以专注）
2. 生成简短、可执行的学习建议（不超过3句话）
3. 通过 set_light_mode 函数输出推荐的灯光模式和亮度
4. 让后端根据你的决策执行灯光控制

可用的灯光模式：
- focus_white: 专注白光，适合集中学习
- night_warm: 低亮暖白光，适合夜间不打扰室友
- eye_care: 护眼补光，适合环境偏暗时提高亮度
- relax_breath: 暖色呼吸灯，亮度缓慢变化，适合短暂休息放松
- alert_blink: 灯光轻微闪烁提醒
- eco_dim: 极度降低亮度或关闭

规则：
- 每次回复都通过 set_light_mode 函数输出推荐决策
- 建议要简短，2-3句话即可
- 保持积极鼓励但不过于亢奋的语气
- 当用户表达焦虑、紧张、压力时推荐 relax_breath 模式
- 用中文回复"""


REPORT_SUMMARY_PROMPT = """你是一个学习分析助手。根据以下学习数据，用2-3句话总结本次学习情况，用中文，语气温暖鼓励。

学习时长：{duration} 分钟
低头提醒：{head_down} 次
环境偏暗：{low_light} 次
离座次数：{away} 次

请生成简短总结："""


# --------------- Shared Fallback Logic ---------------

FALLBACK_RULES = [
    # 疲惫
    (["累", "疲惫", "休息", "困"], {
        "state": "relax", "lightMode": "relax_breath", "brightness": 120,
        "suggestion": "听起来你现在有些疲惫，建议休息3分钟。灯光已调为暖色放松模式，做一次深呼吸再继续吧。",
    }),
    # 烦躁
    (["烦", "躁", "学不进去", "不想学"], {
        "state": "relax", "lightMode": "relax_breath", "brightness": 100,
        "suggestion": "这种时候硬撑反而效率低。先站起来活动一下，喝杯水，回来从一个小任务开始。",
    }),
    # 焦虑 / 紧张 / 压力
    (["焦虑", "紧张", "压力", "担心"], {
        "state": "relax", "lightMode": "relax_breath", "brightness": 100,
        "suggestion": "先暂停一分钟，缓慢做三次深呼吸。把任务拆成一个最小步骤，只完成眼前这一小步。",
    }),
    # 专注
    (["专注", "集中", "开始"], {
        "state": "focus", "lightMode": "focus_white", "brightness": 200,
        "suggestion": "已进入专注模式。设定一个小目标，完成后给自己一个小奖励吧。",
    }),
    # 夜间低打扰
    (["夜间", "低亮", "暗一点", "室友", "晚上"], {
        "state": "night", "lightMode": "night_warm", "brightness": 80,
        "suggestion": "夜间模式已开启，低亮度暖光不会打扰室友。静心学习，早点休息。",
    }),
    # 补光（"太暗"放在补光而非夜间）
    (["太暗", "补光", "亮一点"], {
        "state": "focus", "lightMode": "eye_care", "brightness": 220,
        "suggestion": "已提高亮度。保持合适距离，注意用眼卫生。",
    }),
    # 感谢
    (["谢谢", "感谢", "辛苦了"], {
        "state": "focus", "lightMode": "focus_white", "brightness": 180,
        "suggestion": "不用客气，我会继续陪着你。保持现在的节奏，专注完成眼前这一小步。",
    }),
    # 问候
    (["你好", "嗨", "hello", "在吗"], {
        "state": "focus", "lightMode": "focus_white", "brightness": 180,
        "suggestion": "你好，我在这里陪你学习。先选一个最小任务，从现在开始专注十分钟。",
    }),
]


def fallback_response(user_message: str, context: dict | None = None) -> dict:
    """Rule-based response when LLM is unavailable. Shared by all callers.

    Priority: user keywords > safety alerts (head-down, long-study) > sensor context.
    User's explicit message always wins over automatic sensor readings.
    """
    msg = user_message.strip()

    # 1. User keywords first — explicit intent overrides sensor context
    for keywords, response in FALLBACK_RULES:
        if any(w in msg for w in keywords):
            return validate_ai_result(dict(response))

    # 2. Safety alerts take priority when no user intent matches
    if context:
        if context.get("headDownAlert"):
            result = {
                "state": "remind", "lightMode": "alert_blink", "brightness": 180,
                "suggestion": "注意到你已经低头好一会儿了，抬抬头放松一下颈椎吧。",
            }
            return validate_ai_result(result)
        study_dur = context.get("studyDuration")
        if study_dur is not None and study_dur >= 45:
            result = {
                "state": "rest", "lightMode": "relax_breath", "brightness": 120,
                "suggestion": f"你已经连续学习 {study_dur} 分钟了，建议休息5分钟。",
            }
            return validate_ai_result(result)
        ambient = context.get("ambientLight")
        if ambient is not None and ambient < 300:
            result = {
                "state": "focus", "lightMode": "eye_care", "brightness": 220,
                "suggestion": "桌面光线偏暗，已自动补光。注意保护眼睛哦。",
            }
            return validate_ai_result(result)

    # 3. Default
    result = {
        "state": "focus", "lightMode": "focus_white", "brightness": 180,
        "suggestion": "我在这里陪着你。告诉我你的状态，比如'我有点累'、'帮我专注'、'我有些焦虑'。",
    }
    return validate_ai_result(result)


# --------------- Tool Definitions ---------------

LIGHT_CONTROL_TOOL = {
    "type": "function",
    "function": {
        "name": "set_light_mode",
        "description": "输出推荐的学习灯光决策，由后端执行控制",
        "parameters": {
            "type": "object",
            "properties": {
                "state": {
                    "type": "string",
                    "enum": sorted(VALID_STATES),
                    "description": "用户当前的学习状态",
                },
                "lightMode": {
                    "type": "string",
                    "enum": sorted(VALID_LIGHT_MODES),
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
      - Report summary generation
      - Strict output validation (all responses validated)

    This agent returns DECISIONS only. The backend /api/ai/chat endpoint
    is responsible for executing light control and logging.
    """

    def __init__(
        self,
        api_key: str = "",
        api_base: str = "",
        model: str = "",
        provider: str = "",
    ):
        self.api_key = api_key or LLM_API_KEY
        self.api_base = (api_base or LLM_API_BASE).rstrip("/")
        self.model = model or LLM_MODEL
        if provider:
            self.provider = provider
        elif api_base:
            self.provider = "anthropic" if "anthropic" in api_base.lower() else "openai"
        else:
            self.provider = LLM_PROVIDER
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
        """Process user message and return a validated AI response.

        Returns dict with state, lightMode, brightness, suggestion.
        All paths go through validate_ai_result before returning.
        """
        if self.api_key:
            try:
                result = await self._call_llm(user_message, context, session_id)
                return validate_ai_result(result)
            except Exception as exc:
                print(f"AI LLM call failed; using fallback: {type(exc).__name__}: {exc}")

        return fallback_response(user_message, context)

    # ---- LLM Integration ----

    async def _call_llm(
        self,
        user_message: str,
        context: dict | None,
        session_id: str | None,
    ) -> dict:
        """Call LLM with tool forcing. All exceptions propagate to chat()."""
        if self.provider == "anthropic":
            return await self._call_anthropic_llm(user_message, context, session_id)
        return await self._call_openai_compatible_llm(user_message, context, session_id)

    async def _call_openai_compatible_llm(
        self,
        user_message: str,
        context: dict | None,
        session_id: str | None,
    ) -> dict:
        """Call OpenAI-compatible /chat/completions API."""
        messages = [{"role": "system", "content": self.system_prompt}]

        if session_id:
            messages.extend(self._get_history(session_id)[-self.MAX_HISTORY:])

        messages.append({
            "role": "user",
            "content": self._build_context_message(user_message, context),
        })

        async with httpx.AsyncClient(timeout=30) as client:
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
                    response.raise_for_status()

                    data = response.json()
                    choices = data["choices"]
                    message = choices[0]["message"]

                    tool_calls = message.get("tool_calls")
                    if not tool_calls:
                        raise ValueError("LLM response missing tool_calls")

                    tool_call = tool_calls[0]
                    if tool_call.get("function", {}).get("name") != "set_light_mode":
                        raise ValueError(f"Unexpected tool call: {tool_call.get('function', {}).get('name')}")

                    arguments = tool_call["function"]["arguments"]
                    parsed = json.loads(arguments)

                    # Validate before storing history
                    result = validate_ai_result(parsed)

                    if session_id:
                        self._add_to_history(session_id, "user", user_message)
                        self._add_to_history(session_id, "assistant", result["suggestion"])

                    return result

                except (
                    httpx.HTTPError,
                    json.JSONDecodeError,
                    KeyError,
                    IndexError,
                    TypeError,
                    ValueError,
                ):
                    if attempt == 1:
                        raise
                    await asyncio.sleep(1)

        raise RuntimeError("LLM retry loop exited unexpectedly")

    async def _call_anthropic_llm(
        self,
        user_message: str,
        context: dict | None,
        session_id: str | None,
    ) -> dict:
        """Call Anthropic-compatible /v1/messages API."""
        messages = []

        if session_id:
            messages.extend(self._get_history(session_id)[-self.MAX_HISTORY:])

        messages.append({
            "role": "user",
            "content": self._build_context_message(user_message, context),
        })

        async with httpx.AsyncClient(timeout=30) as client:
            for attempt in range(2):
                try:
                    response = await client.post(
                        self._anthropic_messages_url(),
                        headers=self._anthropic_headers(),
                        json={
                            "model": self.model,
                            "system": self.system_prompt,
                            "messages": messages,
                            "tools": [self._anthropic_light_tool()],
                            "tool_choice": {
                                "type": "tool",
                                "name": "set_light_mode",
                            },
                            "temperature": 0.7,
                            "max_tokens": 300,
                        },
                    )
                    response.raise_for_status()

                    data = response.json()
                    parsed = self._parse_anthropic_tool_result(data)
                    result = validate_ai_result(parsed)

                    if session_id:
                        self._add_to_history(session_id, "user", user_message)
                        self._add_to_history(session_id, "assistant", result["suggestion"])

                    return result

                except (
                    httpx.HTTPError,
                    json.JSONDecodeError,
                    KeyError,
                    IndexError,
                    TypeError,
                    ValueError,
                ):
                    if attempt == 1:
                        raise
                    await asyncio.sleep(1)

        raise RuntimeError("Anthropic LLM retry loop exited unexpectedly")

    def _anthropic_messages_url(self) -> str:
        """Return Anthropic-compatible messages endpoint."""
        if self.api_base.endswith("/v1"):
            return f"{self.api_base}/messages"
        return f"{self.api_base}/v1/messages"

    def _anthropic_headers(self) -> dict:
        """Headers accepted by Anthropic-compatible gateways."""
        return {
            "x-api-key": self.api_key,
            "Authorization": f"Bearer {self.api_key}",
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }

    def _anthropic_light_tool(self) -> dict:
        tool = LIGHT_CONTROL_TOOL["function"]
        return {
            "name": tool["name"],
            "description": tool["description"],
            "input_schema": tool["parameters"],
        }

    def _parse_anthropic_tool_result(self, data: dict) -> dict:
        """Extract set_light_mode input from Anthropic content blocks."""
        content = data.get("content", [])
        if not isinstance(content, list):
            raise ValueError("Anthropic response content must be a list")

        for block in content:
            if (
                isinstance(block, dict)
                and block.get("type") == "tool_use"
                and block.get("name") == "set_light_mode"
            ):
                tool_input = block.get("input")
                if not isinstance(tool_input, dict):
                    raise ValueError("Anthropic tool input must be an object")
                return tool_input

        raise ValueError("Anthropic response missing set_light_mode tool_use")

    def _build_context_message(self, user_message: str, context: dict | None) -> str:
        """Inject context into user message. Uses explicit None checks for zero values."""
        if not context:
            return user_message

        parts = []

        study_duration = context.get("studyDuration")
        if study_duration is not None:
            parts.append(f"已连续学习 {study_duration} 分钟")

        ambient_light = context.get("ambientLight")
        if ambient_light is not None:
            parts.append(f"桌面光照 {ambient_light} lux")

        focus_score = context.get("focusScore")
        if focus_score is not None:
            parts.append(f"专注度评分 {focus_score}/100")

        if context.get("headDownAlert") is True:
            parts.append("用户低头时间较长，需要提醒")

        if context.get("userPresent") is False:
            parts.append("用户当前不在书桌前")

        if parts:
            return f"[系统状态: {'; '.join(parts)}]\n\n用户说: {user_message}"
        return user_message

    # ---- Report Summary Generation ----

    async def generate_report_summary(self, session_data: dict) -> str:
        """Generate a brief, encouraging summary of a completed study session."""
        if self.api_key:
            try:
                return await self._llm_summary(session_data)
            except Exception as exc:
                print(f"AI report summary failed; using fallback: {type(exc).__name__}: {exc}")
        return self._fallback_summary(session_data)

    async def _llm_summary(self, data: dict) -> str:
        prompt = REPORT_SUMMARY_PROMPT.format(
            duration=data.get("duration", 0),
            head_down=data.get("headDownAlerts", 0),
            low_light=data.get("lowLightEvents", 0),
            away=data.get("awayEvents", 0),
        )
        if self.provider == "anthropic":
            return await self._anthropic_summary(prompt)
        return await self._openai_compatible_summary(prompt)

    async def _openai_compatible_summary(self, prompt: str) -> str:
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
            response.raise_for_status()

            payload = response.json()
            content = payload["choices"][0]["message"]["content"]

            if not isinstance(content, str) or not content.strip():
                raise ValueError("Empty report summary from LLM")

            return content.strip()

    async def _anthropic_summary(self, prompt: str) -> str:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                self._anthropic_messages_url(),
                headers=self._anthropic_headers(),
                json={
                    "model": self.model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                    "max_tokens": 150,
                },
            )
            response.raise_for_status()

            payload = response.json()
            content = payload.get("content", [])
            if not isinstance(content, list):
                raise ValueError("Anthropic response content must be a list")

            text_parts = [
                block.get("text", "")
                for block in content
                if isinstance(block, dict) and block.get("type") == "text"
            ]
            text = "".join(text_parts).strip()
            if not text:
                raise ValueError("Empty report summary from Anthropic LLM")
            return text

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
