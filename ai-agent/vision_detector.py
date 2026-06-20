"""
Vision Detection Module — Local Processing Only.

All visual processing happens on the laptop. No image data is ever uploaded.
Only structured detection results (booleans, durations) are sent to the backend.

Detection tasks:
  1. User presence (face detected → user at desk)
  2. Away detection (no face for N seconds → user left)
  3. Head-down detection (face position drops below calibrated threshold)
  4. Focus estimation (face orientation vs screen direction)
"""

from __future__ import annotations

import argparse
import logging
import signal
import statistics
import sys
import time
from dataclasses import dataclass

import httpx

try:
    import cv2
except ImportError:
    cv2 = None

try:
    import mediapipe as mp
except ImportError:
    mp = None

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("vision")

from config import (
    BACKEND_URL, CAMERA_INDEX, CAMERA_WIDTH, CAMERA_HEIGHT,
    HEAD_DOWN_THRESHOLD_SECONDS, AWAY_THRESHOLD_SECONDS,
    FACE_DETECTION_CONFIDENCE, HEAD_DOWN_Y_RATIO,
    FOCUS_DISTRACTION_THRESHOLD, VISION_HEARTBEAT_SECONDS,
    FOCUS_SCORE_UPLOAD_DELTA,
)


@dataclass
class DetectionResult:
    user_present: bool
    head_down: bool
    head_down_duration: float
    away_duration: float
    focus_score: int | None  # 0-100, higher = more focused
    face_y_ratio: float  # calibrated face center Y / frame height
    face_detected: bool = False  # internal only; never uploaded


class VisionDetector:
    """Local vision processor using MediaPipe Face Detection.

    PRIVACY: This class processes webcam frames in local memory only.
    No image data is persisted or transmitted. Only structured results
    (user_present, head_down, etc.) are sent to the backend.
    """

    def __init__(
        self,
        camera_index: int = CAMERA_INDEX,
        initialize_model: bool = True,
    ):
        self.camera_index = camera_index
        self.cap = None

        self.mp_face_detection = None
        self.face_detection = None
        if initialize_model:
            self._initialize_model()

        # State tracking
        self.calibrated_y_ratio: float | None = None
        self.head_down_start: float | None = None
        self.away_start: float | None = None
        self.looking_away_start: float | None = None
        self._last_detection: DetectionResult | None = None
        self.running = False

        # Calibration frame buffer
        self._calib_frames: list[float] = []
        self._calib_start: float | None = None
        self.CALIB_DURATION = 3.0  # seconds

        # Upload throttling state
        self._last_uploaded_result: DetectionResult | None = None
        self._last_upload_time: float | None = None

    def _initialize_model(self):
        """Initialize OpenCV/MediaPipe only when camera processing is requested."""
        if cv2 is None or mp is None:
            raise RuntimeError(
                "Vision dependencies are missing. Run "
                "`pip install -r ai-agent/requirements.txt` first."
            )
        self.mp_face_detection = mp.solutions.face_detection
        self.face_detection = self.mp_face_detection.FaceDetection(
            model_selection=0,
            min_detection_confidence=FACE_DETECTION_CONFIDENCE,
        )

    def start(self, debug: bool = False):
        """Open camera and start detection loop with recovery."""
        if self.face_detection is None:
            self._initialize_model()
        signal.signal(signal.SIGINT, self._handle_shutdown)
        signal.signal(signal.SIGTERM, self._handle_shutdown)

        self._open_camera()
        self.running = True
        mode = "debug preview" if debug else "headless"
        logger.info(f"Camera started ({mode}) — local processing only, no image upload")
        self.run(debug=debug)

    def _open_camera(self) -> bool:
        """Open camera with retry. Returns True on success."""
        if cv2 is None:
            raise RuntimeError("OpenCV is not installed")
        for attempt in range(5):
            self.cap = cv2.VideoCapture(self.camera_index)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)

            if self.cap.isOpened():
                # Reset calibration on reconnect
                self.calibrated_y_ratio = None
                self._calib_frames.clear()
                self._calib_start = None
                self.away_start = None
                self.head_down_start = None
                self._last_detection = None
                return True

            logger.warning(f"Camera open attempt {attempt + 1}/5 failed, retrying...")
            time.sleep(2)

        raise RuntimeError(f"Cannot open camera {self.camera_index} after 5 attempts")

    def stop(self):
        """Release camera resources."""
        self.running = False
        if self.cap:
            self.cap.release()
        if cv2 is not None:
            cv2.destroyAllWindows()
        logger.info("Camera stopped")

    def _handle_shutdown(self, signum, frame):
        """Graceful shutdown on SIGINT/SIGTERM."""
        logger.info(f"Received signal {signum}, shutting down...")
        self.stop()
        sys.exit(0)

    def run(self, debug: bool = False):
        """Main detection loop with camera error recovery."""
        consecutive_errors = 0
        MAX_CONSECUTIVE_ERRORS = 10

        while self.running:
            ret, frame = self.cap.read()
            if not ret or frame is None:
                consecutive_errors += 1
                logger.warning(f"Camera read error ({consecutive_errors}/{MAX_CONSECUTIVE_ERRORS})")

                if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                    logger.error("Too many camera errors, attempting reconnect...")
                    self.cap.release()
                    time.sleep(2)
                    if not self._open_camera():
                        logger.error("Camera reconnect failed, stopping detection")
                        self.running = False
                        break
                    consecutive_errors = 0

                time.sleep(0.5)
                continue

            consecutive_errors = 0  # reset on success

            # Convert BGR to RGB for MediaPipe
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            try:
                results = self.face_detection.process(rgb)
            except Exception as e:
                logger.error(f"MediaPipe processing error: {e}")
                continue

            detection = self._analyze(results, frame.shape[0])

            # Calibration phase
            if self.calibrated_y_ratio is None:
                self._calibrate(detection)
                if debug:
                    cv2.putText(
                        frame, "Calibrating — sit naturally",
                        (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2,
                    )
            elif debug:
                color = (0, 255, 0) if detection.user_present else (0, 0, 255)
                status = "Present" if detection.user_present else "Away"
                if detection.head_down:
                    status += " | HEAD DOWN"
                    color = (0, 165, 255)

                cv2.putText(frame, status, (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
                if detection.focus_score is not None:
                    cv2.putText(
                        frame, f"Focus: {detection.focus_score}",
                        (50, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2,
                    )

            if debug:
                cv2.imshow("AI Study Lamp — Vision (local)", frame)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break

            # Upload only on meaningful state changes or heartbeat.
            self._upload(detection)

            if not debug:
                time.sleep(0.1)

        self.stop()

    def _calibrate(self, detection: DetectionResult):
        """Record face position during initial 3-second calibration."""
        if self._calib_start is None:
            self._calib_start = time.time()

        elapsed = time.time() - self._calib_start
        if detection.face_detected:
            self._calib_frames.append(detection.face_y_ratio)

        if elapsed >= self.CALIB_DURATION:
            if self._calib_frames:
                self.calibrated_y_ratio = statistics.median(self._calib_frames)
                logger.info(f"Calibrated face Y ratio: {self.calibrated_y_ratio:.3f}")
            else:
                self.calibrated_y_ratio = HEAD_DOWN_Y_RATIO
                logger.warning("Calibration fallback to default")
            self._calib_frames.clear()

    def _analyze(self, results, frame_height: int) -> DetectionResult:
        """Analyze MediaPipe results and return structured detection."""
        now = time.time()

        if results.detections:
            # Face detected — user is present
            detection = results.detections[0]
            bbox = detection.location_data.relative_bounding_box
            face_center_y = bbox.ymin + bbox.height / 2
            face_x = bbox.xmin + bbox.width / 2

            # Away tracking
            self.away_start = None

            # Head-down check (relative to calibrated position)
            head_down = False
            head_down_dur = 0.0
            if self.calibrated_y_ratio is not None:
                # Face lower than calibration = head down
                head_threshold = self.calibrated_y_ratio + 0.08
                if face_center_y > head_threshold:
                    if self.head_down_start is None:
                        self.head_down_start = now
                    head_down_dur = now - self.head_down_start
                    head_down = head_down_dur >= HEAD_DOWN_THRESHOLD_SECONDS
                else:
                    self.head_down_start = None
                    head_down_dur = 0.0

            # Focus estimation (simplified: face centered = focused)
            focus_score = None
            if self.calibrated_y_ratio is not None:
                # Face not centered horizontally → possibly distracted
                horizontal_dev = abs(face_x - 0.5)
                vertical_dev = abs(face_center_y - self.calibrated_y_ratio)
                # Score from 0-100
                focus_score = max(0, 100 - int((horizontal_dev * 200 + vertical_dev * 150)))

            result = DetectionResult(
                user_present=True,
                head_down=head_down,
                head_down_duration=head_down_dur,
                away_duration=0.0,
                focus_score=focus_score,
                face_y_ratio=face_center_y,
                face_detected=True,
            )
            self._last_detection = result
            return result
        else:
            # No face detected
            self.head_down_start = None

            if self.away_start is None:
                self.away_start = now
            away_dur = now - self.away_start

            # Tolerate transient missed detections until the away threshold.
            user_present = away_dur < AWAY_THRESHOLD_SECONDS
            last_focus_score = (
                self._last_detection.focus_score
                if user_present and self._last_detection is not None
                else None
            )
            last_face_y = (
                self._last_detection.face_y_ratio
                if user_present and self._last_detection is not None
                else 0.0
            )
            result = DetectionResult(
                user_present=user_present,
                head_down=False,
                head_down_duration=0.0,
                away_duration=away_dur,
                focus_score=last_focus_score,
                face_y_ratio=last_face_y,
                face_detected=False,
            )
            self._last_detection = result
            return result

    def _should_upload(
        self,
        detection: DetectionResult,
        now: float | None = None,
    ) -> bool:
        """Return whether the result should be uploaded under the throttle policy."""
        now = time.time() if now is None else now
        previous = self._last_uploaded_result

        if previous is None or self._last_upload_time is None:
            return True
        if detection.user_present != previous.user_present:
            return True
        if detection.head_down != previous.head_down:
            return True

        current_focus = detection.focus_score if detection.focus_score is not None else 0
        previous_focus = previous.focus_score if previous.focus_score is not None else 0
        if abs(current_focus - previous_focus) > FOCUS_SCORE_UPLOAD_DELTA:
            return True

        return now - self._last_upload_time >= VISION_HEARTBEAT_SECONDS

    def _record_upload_attempt(self, detection: DetectionResult, now: float):
        """Record an attempt so backend outages cannot cause frame-rate request storms."""
        self._last_uploaded_result = DetectionResult(**vars(detection))
        self._last_upload_time = now

    def _upload(
        self,
        detection: DetectionResult,
        max_retries: int = 2,
        now: float | None = None,
    ) -> bool:
        """Send structured detection result to backend with retry. No image data.

        Payload matches frozen contract: exactly 4 fields, no timestamp.
        """
        now = time.time() if now is None else now
        if not self._should_upload(detection, now):
            return False

        self._record_upload_attempt(detection, now)
        payload = {
            "userPresent": detection.user_present,
            "headDown": detection.head_down,
            "headDownDuration": max(0, int(detection.head_down_duration)),
            "focusScore": (
                detection.focus_score
                if detection.focus_score is not None
                else 0
            ),
        }

        for attempt in range(max_retries):
            try:
                response = httpx.post(
                    f"{BACKEND_URL}/api/sensor/vision",
                    json=payload,
                    timeout=2.0,
                )
                response.raise_for_status()
                return True
            except httpx.HTTPStatusError as e:
                if attempt == max_retries - 1:
                    logger.warning(f"Backend rejected vision data: {e.response.status_code}")
            except httpx.ConnectError:
                if attempt == max_retries - 1:
                    logger.debug("Backend unreachable, detection continues locally")
            except httpx.ReadTimeout:
                if attempt == max_retries - 1:
                    logger.debug("Upload timeout, skipping")
            except Exception as e:
                if attempt == max_retries - 1:
                    logger.debug(f"Upload failed: {e}")
        return False

    def start_headless(self):
        """Backward-compatible headless entry point."""
        self.start(debug=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="心光伴学本地视觉检测")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--debug",
        action="store_true",
        help="显示本地摄像头预览和检测状态",
    )
    mode_group.add_argument(
        "--headless",
        action="store_true",
        help="无 GUI 运行（默认模式）",
    )
    parser.add_argument(
        "--camera",
        type=int,
        default=CAMERA_INDEX,
        help="摄像头索引，默认读取 CAMERA_INDEX",
    )
    args = parser.parse_args()

    detector = None
    try:
        detector = VisionDetector(camera_index=args.camera)
        detector.start(debug=args.debug)
    except RuntimeError as exc:
        logger.error(str(exc))
        sys.exit(1)
    except KeyboardInterrupt:
        if detector is not None:
            detector.stop()
