"""Configuration for AI Agent and Vision Module."""

import os

# Backend API
BACKEND_URL = os.environ.get("BACKEND_URL", "http://127.0.0.1:8000")

# LLM API
#
# Supported providers:
# - openai: OpenAI-compatible /chat/completions API
# - anthropic: Anthropic-compatible /v1/messages API
#
# The ANTHROPIC_* variables are accepted because several DeepSeek/Claude-compatible
# launch commands use those names.
ANTHROPIC_AUTH_TOKEN = (
    os.environ.get("ANTHROPIC_AUTH_TOKEN", "")
    or os.environ.get("ANTHROPIC_API_KEY", "")
)
ANTHROPIC_BASE_URL = os.environ.get("ANTHROPIC_BASE_URL", "").rstrip("/")
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "")

LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "").strip().lower()
if not LLM_PROVIDER:
    LLM_PROVIDER = "anthropic" if ANTHROPIC_AUTH_TOKEN and ANTHROPIC_BASE_URL else "openai"

LLM_API_KEY = os.environ.get("LLM_API_KEY", "") or (
    ANTHROPIC_AUTH_TOKEN if LLM_PROVIDER == "anthropic" else ""
)
LLM_API_BASE = (
    os.environ.get("LLM_API_BASE", "").rstrip("/")
    or (ANTHROPIC_BASE_URL if LLM_PROVIDER == "anthropic" else "https://api.openai.com/v1")
)
LLM_MODEL = (
    os.environ.get("LLM_MODEL", "")
    or (ANTHROPIC_MODEL if LLM_PROVIDER == "anthropic" else "gpt-4o-mini")
)

# Camera
CAMERA_INDEX = int(os.environ.get("CAMERA_INDEX", "1"))
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480
BLACK_FRAME_MEAN_THRESHOLD = float(
    os.environ.get("BLACK_FRAME_MEAN_THRESHOLD", "2.0")
)
BLACK_FRAME_MAX_THRESHOLD = int(
    os.environ.get("BLACK_FRAME_MAX_THRESHOLD", "10")
)

# Detection thresholds
HEAD_DOWN_THRESHOLD_SECONDS = 10  # demo: 5-10s; real: 60-120s
AWAY_THRESHOLD_SECONDS = 10      # demo: 5-10s; real: 30-60s
FACE_DETECTION_CONFIDENCE = 0.5
FACE_MESH_CONFIDENCE = 0.5

# Head-down detection is calibrated per user from Face Mesh head pose.
HEAD_DOWN_PITCH_DELTA_DEGREES = 12.0
HEAD_POSE_LOSS_GRACE_SECONDS = 2.0
CALIBRATION_DURATION_SECONDS = 5.0
CALIBRATION_MIN_SAMPLES = 30
CALIBRATION_MAX_GAP_SECONDS = 0.5
CALIBRATION_MAX_PITCH_STDDEV = 3.0

# Focus detection
FOCUS_DISTRACTION_THRESHOLD = 120  # seconds of looking away before alert

# Upload throttling
VISION_HEARTBEAT_SECONDS = 2.0
FOCUS_SCORE_UPLOAD_DELTA = 10
