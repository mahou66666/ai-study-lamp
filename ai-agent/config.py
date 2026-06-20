"""Configuration for AI Agent and Vision Module."""

import os

# Backend API
BACKEND_URL = os.environ.get("BACKEND_URL", "http://127.0.0.1:8000")

# LLM API
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_API_BASE = os.environ.get("LLM_API_BASE", "https://api.openai.com/v1")
LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")

# Camera
CAMERA_INDEX = int(os.environ.get("CAMERA_INDEX", "0"))
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480

# Detection thresholds
HEAD_DOWN_THRESHOLD_SECONDS = 10  # demo: 5-10s; real: 60-120s
AWAY_THRESHOLD_SECONDS = 10      # demo: 5-10s; real: 30-60s
FACE_DETECTION_CONFIDENCE = 0.5

# Head-down: if face center Y drops below this ratio of frame height
# (calibrated per user during initial setup)
HEAD_DOWN_Y_RATIO = 0.65

# Focus detection
FOCUS_DISTRACTION_THRESHOLD = 120  # seconds of looking away before alert

# Upload throttling
VISION_HEARTBEAT_SECONDS = 2.0
FOCUS_SCORE_UPLOAD_DELTA = 10
