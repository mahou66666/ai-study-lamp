"""
AI Agent service for language understanding, suggestion generation, and light mode recommendations.

This service handles what the rule engine doesn't:
- Understanding subjective user state ("我有点累")
- Generating personalized study advice
- Explaining current learning status
- Producing report summaries

High-frequency control stays in the rule engine.
"""

import os

# System prompt for the AI Agent
SYSTEM_PROMPT = """你是一个名叫"心光"的学习陪伴助手，专门帮助大学生在宿舍中更好地学习。

你的职责：
1. 理解用户的主观状态（如疲惫、烦躁、难以专注）
2. 生成简短、可执行的学习建议（不超过3句话）
3. 推荐合适的灯光模式
4. 解释当前学习状态

灯光模式参考：
- focus: 专注白光，适合集中学习
- night: 低亮暖白光，适合夜间不打扰室友
- relax: 暖色呼吸灯，适合短暂休息
- remind: 轻微闪烁提醒
- eco: 降低亮度或关闭

规则：
- 建议要简短，2-3句话即可
- 每次回复都包含 state、lightMode、brightness、suggestion 四个字段
- 如果用户说累/烦/学不进去，就建议休息并切换到 relax 模式
- 如果用户说想专注/开始学习，就切换到 focus 模式
- 如果用户提到夜间/低亮度，就切换到 night 模式
- 保持积极鼓励的语气，但不要过于亢奋
- 用中文回复"""


class AIAgentService:
    """AI Agent with LLM integration.

    In production, this calls an LLM API (OpenAI-compatible).
    For development, it includes a fallback rule-based responder.
    """

    def __init__(self):
        self.api_key = os.environ.get("LLM_API_KEY", "")
        self.api_base = os.environ.get("LLM_API_BASE", "https://api.openai.com/v1")
        self.model = os.environ.get("LLM_MODEL", "gpt-4o-mini")

    async def chat(self, user_message: str) -> dict:
        """Process user message and return AI response with light control params.

        Returns dict with: state, lightMode, brightness, suggestion
        """
        # If API key is configured, call the real LLM
        if self.api_key:
            return await self._call_llm(user_message)

        # Otherwise use rule-based fallback
        return self._fallback_response(user_message)

    async def _call_llm(self, user_message: str) -> dict:
        """Call LLM API with tool definitions for light control."""
        import httpx

        tools = [
            {
                "type": "function",
                "function": {
                    "name": "set_light_mode",
                    "description": "切换灯光模式",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "state": {
                                "type": "string",
                                "enum": ["focus", "night", "relax", "remind", "rest", "idle"],
                                "description": "学习状态",
                            },
                            "lightMode": {
                                "type": "string",
                                "enum": ["focus_white", "night_warm", "warm_breathing", "blink_reminder", "eco_dim"],
                                "description": "灯光模式",
                            },
                            "brightness": {
                                "type": "integer",
                                "minimum": 0,
                                "maximum": 255,
                                "description": "亮度值",
                            },
                            "suggestion": {
                                "type": "string",
                                "description": "给用户的学习建议（中文，2-3句话）",
                            },
                        },
                        "required": ["state", "lightMode", "brightness", "suggestion"],
                    },
                },
            }
        ]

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
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_message},
                    ],
                    "tools": tools,
                    "tool_choice": {"type": "function", "function": {"name": "set_light_mode"}},
                    "temperature": 0.7,
                    "max_tokens": 300,
                },
            )
            data = response.json()
            tool_call = data["choices"][0]["message"]["tool_calls"][0]
            import json
            return json.loads(tool_call["function"]["arguments"])

    def _fallback_response(self, user_message: str) -> dict:
        """Rule-based fallback when LLM is not configured."""
        msg = user_message.strip()

        if any(w in msg for w in ["累", "疲惫", "休息", "困"]):
            return {
                "state": "relax",
                "lightMode": "warm_breathing",
                "brightness": 120,
                "suggestion": "听起来你现在有些疲惫，建议休息3分钟。灯光已切换为暖色放松模式，做一次深呼吸再继续吧。",
            }
        elif any(w in msg for w in ["烦", "躁", "学不进去", "不想学"]):
            return {
                "state": "relax",
                "lightMode": "warm_breathing",
                "brightness": 100,
                "suggestion": "这种时候硬撑反而效率低。先站起来活动一下，喝杯水，回来从一个简单任务开始。",
            }
        elif any(w in msg for w in ["专注", "集中", "开始", "学习"]):
            return {
                "state": "focus",
                "lightMode": "focus_white",
                "brightness": 200,
                "suggestion": "已进入专注模式。设定一个小目标，完成后给自己一个奖励吧。",
            }
        elif any(w in msg for w in ["夜间", "低亮", "暗一点", "室友"]):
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
                "suggestion": "我在这里陪着你。有什么需要就告诉我，比如'我有点累'、'帮我专注'。",
            }
