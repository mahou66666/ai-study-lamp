"""
Backend AI Agent service — thin wrapper around the canonical ai-agent module.

This module delegates all AI logic to ai-agent/ai_agent.py to avoid code duplication.
The backend only handles: API routing, database logging, and system health.
"""

import os
import sys

# Ensure ai-agent/ is importable from backend
_agent_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "ai-agent"))
if _agent_path not in sys.path:
    sys.path.insert(0, _agent_path)

from ai_agent import AIAgent, fallback_response


class AIAgentService:
    """Thin wrapper that delegates to the canonical AIAgent.

    The backend exposes this through FastAPI routes in app/api/ai.py.
    All AI logic lives in ai-agent/ai_agent.py — the single source of truth.
    """

    def __init__(self):
        self._agent = AIAgent()

    async def chat(
        self,
        user_message: str,
        context: dict | None = None,
        session_id: str | None = None,
    ) -> dict:
        """Forward to canonical AIAgent.chat()."""
        return await self._agent.chat(user_message, context=context, session_id=session_id)

    async def generate_report_summary(self, session_data: dict) -> str:
        """Forward to canonical AIAgent.generate_report_summary()."""
        return await self._agent.generate_report_summary(session_data)

    def fallback(self, user_message: str, context: dict | None = None) -> dict:
        """Synchronous fallback, useful for health checks."""
        return fallback_response(user_message, context)

    def clear_session(self, session_id: str):
        """Clear conversation history for a session."""
        self._agent.clear_history(session_id)
