"""
AI Agent — LLM-based learning companion.

Handles:
  1. Understanding user subjective state via natural language
  2. Generating personalized study advice
  3. Recommending and controlling light modes via backend API
  4. Producing learning report summaries

High-frequency sensor→action logic stays in the rule engine (backend).
This agent handles language-understanding tasks only.
"""

import json
import os
import httpx

from config import LLM_API_KEY, LLM_API_BASE, LLM_MODEL, BACKEND_URL


def load_system_prompt() -> str:
    """Load system prompt from file."""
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
- blink_reminder: 轻微闪烁提醒，适合低头过久提示
- eco_dim: 降低亮度或关闭

规则：
- 每次回复都要通过 set_light_mode 函数设置灯光
- 如果用户说累/烦/学不进去，就建议休息并切换到 warm_breathing 模式
- 如果用户说想专注/开始学习，就切换到 focus_white 模式
- 如果用户提到夜间/低亮度/室友，就切换到 night_warm 模式
- 建议要简短，2-3句话即可
- 保持积极鼓励但不过于亢奋的语气
- 用中文回复"""


class AIAgent:
    """AI learning companion agent with LLM backend."""

    def __init__(self):
        self.api_key = LLM_API_KEY
        self.api_base = LLM_API_BASE
        self.model = LLM_MODEL
        self.system_prompt = load_system_prompt()

        self.tools = [
            {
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
                                "type": "integer",
                                "minimum": 0,
                                "maximum": 255,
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
        ]

    async def chat(self, user_message: str, context: dict | None = None) -> dict:
        """Process user message and return AI response with light control.

        Args:
            user_message: User's natural language input
            context: Optional current state {studyDuration, ambientLight, etc.}

        Returns:
            dict with state, lightMode, brightness, suggestion
        """
        # Build context-aware user message
        user_content = user_message
        if context:
            ctx_parts = []
            if "studyDuration" in context:
                ctx_parts.append(f"当前已学习 {context['studyDuration']} 分钟")
            if "ambientLight" in context:
                ctx_parts.append(f"桌面光照 {context['ambientLight']} lux")
            if "headDownAlert" in context and context["headDownAlert"]:
                ctx_parts.append("用户已低头较长时间")
            if ctx_parts:
                user_content = f"[当前状态: {'; '.join(ctx_parts)}]\n用户说: {user_message}"

        # If no API key configured, use rule-based fallback
        if not self.api_key:
            return self._fallback(user_message)

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                f"{self.api_base}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": self.system_prompt},
                        {"role": "user", "content": user_content},
                    ],
                    "tools": self.tools,
                    "tool_choice": {"type": "function", "function": {"name": "set_light_mode"}},
                    "temperature": 0.7,
                    "max_tokens": 300,
                },
            )
            data = response.json()

            tool_call = data["choices"][0]["message"]["tool_calls"][0]
            result = json.loads(tool_call["function"]["arguments"])

            # Actually control the light via backend
            await self._control_light(result)

            return result

    async def _control_light(self, ai_result: dict):
        """Call backend API to execute the AI-recommended light mode."""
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
            pass  # Light control is best-effort

    def _fallback(self, user_message: str) -> dict:
        """Rule-based fallback when LLM API is not available."""
        msg = user_message.strip()

        if any(w in msg for w in ["累", "疲惫", "休息", "困"]):
            return {
                "state": "relax",
                "lightMode": "warm_breathing",
                "brightness": 120,
                "suggestion": "听起来你现在有些疲惫，建议休息3分钟。灯光已切换为暖色放松模式，可以做一次深呼吸再继续。",
            }
        elif any(w in msg for w in ["烦", "躁", "学不进去", "不想学"]):
            return {
                "state": "relax",
                "lightMode": "warm_breathing",
                "brightness": 100,
                "suggestion": "这种时候硬撑反而效率低。先站起来活动一下，喝杯水，回来从一个小任务开始。",
            }
        elif any(w in msg for w in ["专注", "集中", "开始"]):
            return {
                "state": "focus",
                "lightMode": "focus_white",
                "brightness": 200,
                "suggestion": "已进入专注模式。设定一个小目标，完成后给自己一个小奖励吧。",
            }
        elif any(w in msg for w in ["夜间", "低亮", "暗一点", "室友", "晚上"]):
            return {
                "state": "night",
                "lightMode": "night_warm",
                "brightness": 80,
                "suggestion": "夜间模式已开启，低亮度暖光不会打扰室友。静心学习，早点休息。",
            }
        elif any(w in msg for w in ["亮", "补光", "暗"]):
            return {
                "state": "focus",
                "lightMode": "focus_white",
                "brightness": 220,
                "suggestion": "已提高亮度。保持合适距离，注意用眼卫生。",
            }
        else:
            return {
                "state": "focus",
                "lightMode": "focus_white",
                "brightness": 180,
                "suggestion": "我在这里陪着你。有什么需要就告诉我，比如'我有点累'、'帮我专注'、'我想休息一下'。",
            }


# CLI entry point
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
