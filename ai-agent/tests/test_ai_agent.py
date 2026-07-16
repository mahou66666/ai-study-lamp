"""Unit tests for AI Agent — fallback, validation, context, LLM error handling."""

import asyncio
import json
import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

# Ensure ai-agent/ is importable
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
os.environ.setdefault("LLM_API_KEY", "")

from ai_agent import (
    AIAgent,
    fallback_response,
    validate_ai_result,
    VALID_STATES,
    VALID_LIGHT_MODES,
    FALLBACK_RULES,
)


# ==================== Fallback Coverage ====================

class TestFallbackCoverage:
    @pytest.mark.parametrize("message,state,mode,brightness", [
        ("我好累", "relax", "relax_breath", 120),
        ("太疲惫了不想学", "relax", "relax_breath", 120),
        ("学不进去，好烦", "relax", "relax_breath", 100),
        ("很烦躁不想学习", "relax", "relax_breath", 100),
        ("我有些焦虑", "relax", "relax_breath", 100),
        ("考试压力好大", "relax", "relax_breath", 100),
        ("好紧张担心考不好", "relax", "relax_breath", 100),
        ("帮我专注", "focus", "focus_white", 200),
        ("晚上别打扰室友", "night", "night_warm", 80),
        ("桌面太暗，帮我补光", "focus", "eye_care", 220),
        ("亮一点看不清", "focus", "eye_care", 220),
        ("谢谢你", "focus", "focus_white", 180),
        ("你好", "focus", "focus_white", 180),
    ])
    def test_fallback_keywords(self, message, state, mode, brightness):
        result = fallback_response(message)
        assert result["state"] == state
        assert result["lightMode"] == mode
        assert result["brightness"] == brightness
        assert len(result["suggestion"]) > 0
        # Every fallback result passes validation
        assert validate_ai_result(result) == result

    def test_default_response(self):
        result = fallback_response("xyz123unknown")
        assert result["state"] == "focus"
        assert result["lightMode"] == "focus_white"
        assert validate_ai_result(result) == result

    def test_head_down_context_priority(self):
        result = fallback_response("继续学习", {"headDownAlert": True})
        assert result["lightMode"] == "alert_blink"
        assert result["state"] == "remind"

    def test_study_duration_context(self):
        result = fallback_response("继续", {"studyDuration": 50})
        assert result["state"] == "rest"
        assert result["lightMode"] == "relax_breath"
        assert "50" in result["suggestion"]

    def test_low_light_context(self):
        result = fallback_response("继续学习", {"ambientLight": 200})
        assert result["lightMode"] == "eye_care"
        assert result["brightness"] == 220

    def test_context_does_not_trigger_when_normal(self):
        """Normal study duration (<45) should fall through to keywords/default."""
        result = fallback_response("继续学习", {"studyDuration": 10})
        # Not rest — falls through to default
        assert result["state"] != "rest"


# ==================== Falsy Context Values ====================

class TestContextFalsyHandling:
    def test_zero_study_duration_not_lost(self):
        agent = AIAgent()
        msg = agent._build_context_message("继续", {"studyDuration": 0})
        assert "已连续学习 0" in msg

    def test_zero_ambient_light_not_lost(self):
        agent = AIAgent()
        msg = agent._build_context_message("继续", {"ambientLight": 0})
        assert "桌面光照 0" in msg

    def test_zero_focus_score_not_lost(self):
        agent = AIAgent()
        msg = agent._build_context_message("继续", {"focusScore": 0})
        assert "专注度评分 0" in msg

    def test_false_user_present_present(self):
        agent = AIAgent()
        msg = agent._build_context_message("继续", {"userPresent": False})
        assert "不在书桌前" in msg

    def test_no_context_returns_raw(self):
        agent = AIAgent()
        msg = agent._build_context_message("你好", None)
        assert msg == "你好"


# ==================== Output Validation ====================

class TestValidateAIResult:
    def test_valid_result_passes(self):
        result = {"state": "focus", "lightMode": "focus_white", "brightness": 180, "suggestion": "加油"}
        assert validate_ai_result(result) == result

    def test_not_dict_fails(self):
        with pytest.raises(ValueError, match="must be an object"):
            validate_ai_result(["not", "dict"])

    def test_missing_field_fails(self):
        with pytest.raises(ValueError):
            validate_ai_result({"state": "focus", "lightMode": "focus_white", "brightness": 180})

    def test_extra_field_fails(self):
        with pytest.raises(ValueError, match="exactly"):
            validate_ai_result({"state": "focus", "lightMode": "focus_white", "brightness": 180, "suggestion": "加油", "extra": "nope"})

    def test_invalid_state_fails(self):
        with pytest.raises(ValueError, match="Invalid AI state"):
            validate_ai_result({"state": "invalid", "lightMode": "focus_white", "brightness": 180, "suggestion": "x"})

    def test_invalid_light_mode_fails(self):
        with pytest.raises(ValueError, match="Invalid light mode"):
            validate_ai_result({"state": "focus", "lightMode": "warm_breathing", "brightness": 180, "suggestion": "x"})

    def test_brightness_bool_fails(self):
        with pytest.raises(ValueError, match="must be an integer"):
            validate_ai_result({"state": "focus", "lightMode": "focus_white", "brightness": True, "suggestion": "x"})

    def test_brightness_string_fails(self):
        with pytest.raises(ValueError, match="must be an integer"):
            validate_ai_result({"state": "focus", "lightMode": "focus_white", "brightness": "180", "suggestion": "x"})

    def test_brightness_negative_fails(self):
        with pytest.raises(ValueError, match="out of range"):
            validate_ai_result({"state": "focus", "lightMode": "focus_white", "brightness": -1, "suggestion": "x"})

    def test_brightness_over_255_fails(self):
        with pytest.raises(ValueError, match="out of range"):
            validate_ai_result({"state": "focus", "lightMode": "focus_white", "brightness": 256, "suggestion": "x"})

    def test_empty_suggestion_fails(self):
        with pytest.raises(ValueError, match="non-empty"):
            validate_ai_result({"state": "focus", "lightMode": "focus_white", "brightness": 180, "suggestion": ""})

    def test_all_six_modes_valid(self):
        for mode in VALID_LIGHT_MODES:
            assert validate_ai_result({"state": "focus", "lightMode": mode, "brightness": 180, "suggestion": "ok"})

    def test_all_states_valid(self):
        for state in VALID_STATES:
            assert validate_ai_result({"state": state, "lightMode": "focus_white", "brightness": 180, "suggestion": "ok"})


# ==================== LLM Exception Fallback ====================

@pytest.mark.asyncio
class TestLLMExceptionFallback:
    @pytest.fixture
    def agent_with_key(self):
        return AIAgent(api_key="fake-key", api_base="http://fake-api.test", model="test-model")

    async def assert_fallback_on_exception(self, agent, mock_post):
        """Helper: mock.post raises, chat() returns valid fallback."""
        result = await agent.chat("我有点累")
        assert result["state"] == "relax"
        assert result["lightMode"] == "relax_breath"
        # verify mock was called
        mock_post.assert_called()

    @patch("httpx.AsyncClient.post")
    async def test_timeout_falls_back(self, mock_post, agent_with_key):
        mock_post.side_effect = httpx.ReadTimeout("timeout")
        result = await agent_with_key.chat("我有点累")
        assert result["state"] == "relax"

    @patch("httpx.AsyncClient.post")
    async def test_http_500_falls_back(self, mock_post, agent_with_key):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.side_effect = httpx.HTTPStatusError("err", request=MagicMock(), response=MagicMock(status_code=500))
        mock_post.return_value = mock_resp
        result = await agent_with_key.chat("我有点累")
        assert result["state"] == "relax"

    @patch("httpx.AsyncClient.post")
    async def test_non_json_falls_back(self, mock_post, agent_with_key):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.side_effect = json.JSONDecodeError("bad", "", 0)
        mock_post.return_value = mock_resp
        result = await agent_with_key.chat("我有点累")
        assert result["state"] == "relax"

    @patch("httpx.AsyncClient.post")
    async def test_no_choices_falls_back(self, mock_post, agent_with_key):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {"choices": []}
        mock_post.return_value = mock_resp
        result = await agent_with_key.chat("我有点累")
        assert result["state"] == "relax"

    @patch("httpx.AsyncClient.post")
    async def test_no_tool_calls_falls_back(self, mock_post, agent_with_key):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": "no tool", "tool_calls": None}}]
        }
        mock_post.return_value = mock_resp
        result = await agent_with_key.chat("我有点累")
        assert result["state"] == "relax"

    @patch("httpx.AsyncClient.post")
    async def test_wrong_tool_name_falls_back(self, mock_post, agent_with_key):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {
            "choices": [{"message": {"tool_calls": [
                {"function": {"name": "wrong_tool", "arguments": "{}"}}
            ]}}]
        }
        mock_post.return_value = mock_resp
        result = await agent_with_key.chat("我有点累")
        assert result["state"] == "relax"

    @patch("httpx.AsyncClient.post")
    async def test_bad_arguments_json_falls_back(self, mock_post, agent_with_key):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {
            "choices": [{"message": {"tool_calls": [
                {"function": {"name": "set_light_mode", "arguments": "not json"}}
            ]}}]
        }
        mock_post.return_value = mock_resp
        result = await agent_with_key.chat("我有点累")
        assert result["state"] == "relax"

    @patch("httpx.AsyncClient.post")
    async def test_invalid_mode_in_tool_call_falls_back(self, mock_post, agent_with_key):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {
            "choices": [{"message": {"tool_calls": [
                {"function": {"name": "set_light_mode", "arguments": json.dumps({
                    "state": "focus", "lightMode": "bad_mode",
                    "brightness": 180, "suggestion": "ok"
                })}}
            ]}}]
        }
        mock_post.return_value = mock_resp
        result = await agent_with_key.chat("我有点累")
        assert result["state"] == "relax"


# ==================== LLM Success Path ====================

@pytest.mark.asyncio
class TestLLMSuccessPath:
    @pytest.fixture
    def agent_with_key(self):
        return AIAgent(api_key="fake-key", api_base="http://fake-api.test", model="test-model")

    @patch("httpx.AsyncClient.post")
    async def test_success_returns_valid_result(self, mock_post, agent_with_key):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {
            "choices": [{"message": {"tool_calls": [
                {"function": {"name": "set_light_mode", "arguments": json.dumps({
                    "state": "focus", "lightMode": "focus_white",
                    "brightness": 200, "suggestion": "加油！"
                })}}
            ]}}]
        }
        mock_post.return_value = mock_resp

        result = await agent_with_key.chat("开始学习")
        assert result["state"] == "focus"
        assert result["lightMode"] == "focus_white"
        assert result["brightness"] == 200

    @patch("httpx.AsyncClient.post")
    async def test_success_writes_history(self, mock_post, agent_with_key):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {
            "choices": [{"message": {"tool_calls": [
                {"function": {"name": "set_light_mode", "arguments": json.dumps({
                    "state": "focus", "lightMode": "focus_white",
                    "brightness": 180, "suggestion": "好的"
                })}}
            ]}}]
        }
        mock_post.return_value = mock_resp

        await agent_with_key.chat("开始学习", session_id="s1")
        history = agent_with_key._get_history("s1")
        assert len(history) == 2
        assert history[0]["role"] == "user"
        assert history[1]["role"] == "assistant"

    @patch("httpx.AsyncClient.post")
    async def test_invalid_result_not_written_to_history(self, mock_post, agent_with_key):
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {
            "choices": [{"message": {"tool_calls": [
                {"function": {"name": "set_light_mode", "arguments": json.dumps({
                    "state": "bad", "lightMode": "focus_white",
                    "brightness": 180, "suggestion": "ok"
                })}}
            ]}}]
        }
        mock_post.return_value = mock_resp

        result = await agent_with_key.chat("test", session_id="s1")
        # Falls back — history should NOT have the bad result
        assert result["state"] == "focus"  # default fallback
        history = agent_with_key._get_history("s1")
        assert len(history) == 0  # nothing added (invalid, fell through to fallback)

    @patch("httpx.AsyncClient.post")
    async def test_anthropic_success_returns_valid_result(self, mock_post):
        agent = AIAgent(
            api_key="fake-key",
            api_base="https://api.deepseek.com/anthropic",
            model="test-model",
            provider="anthropic",
        )
        mock_resp = MagicMock()
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.return_value = {
            "content": [
                {
                    "type": "tool_use",
                    "name": "set_light_mode",
                    "input": {
                        "state": "relax",
                        "lightMode": "relax_breath",
                        "brightness": 120,
                        "suggestion": "先休息三分钟，再继续一个小任务。",
                    },
                }
            ]
        }
        mock_post.return_value = mock_resp

        result = await agent.chat("我有点累", session_id="s1")

        assert result["state"] == "relax"
        assert result["lightMode"] == "relax_breath"
        assert result["brightness"] == 120
        assert mock_post.call_args.args[0] == "https://api.deepseek.com/anthropic/v1/messages"
        assert mock_post.call_args.kwargs["headers"]["x-api-key"] == "fake-key"
        assert mock_post.call_args.kwargs["json"]["tool_choice"]["name"] == "set_light_mode"


# ==================== Non-Blocking Retry ====================

@pytest.mark.asyncio
class TestAsyncRetryBehavior:
    @pytest.fixture
    def agent_with_key(self):
        return AIAgent(api_key="fake-key", api_base="http://fake-api.test", model="test-model")

    @patch("ai_agent.asyncio.sleep", new_callable=AsyncMock)
    @patch("httpx.AsyncClient.post")
    async def test_retry_sleeps_async(self, mock_post, mock_sleep, agent_with_key):
        # First call fails, second succeeds
        mock_post.side_effect = [
            httpx.ReadTimeout("timeout"),
            MagicMock(
                raise_for_status=lambda: None,
                json=lambda: {
                    "choices": [{"message": {"tool_calls": [
                        {"function": {"name": "set_light_mode", "arguments": json.dumps({
                            "state": "focus", "lightMode": "focus_white",
                            "brightness": 180, "suggestion": "ok"
                        })}}
                    ]}}]
                },
            ),
        ]

        result = await agent_with_key.chat("test")
        assert result["state"] == "focus"
        mock_sleep.assert_awaited_once_with(1)
        assert mock_post.call_count == 2
