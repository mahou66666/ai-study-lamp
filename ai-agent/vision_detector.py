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

import logging
import signal
import sys
import time
from dataclasses import dataclass

import cv2
import mediapipe as mp
import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("vision")

from config import (
    BACKEND_URL, CAMERA_INDEX, CAMERA_WIDTH, CAMERA_HEIGHT,
    HEAD_DOWN_THRESHOLD_SECONDS, AWAY_THRESHOLD_SECONDS,
    FACE_DETECTION_CONFIDENCE, HEAD_DOWN_Y_RATIO,
    FOCUS_DISTRACTION_THRESHOLD,
)


@dataclass
class DetectionResult:
    user_present: bool
    head_down: bool
    head_down_duration: float
    away_duration: float
    focus_score: int | None  # 0-100, higher = more focused
    face_y_ratio: float  # calibrated face center Y / frame height


class VisionDetector:
    """Local vision processor using MediaPipe Face Detection.

    PRIVACY: This class processes webcam frames in local memory only.
    No image data is persisted or transmitted. Only structured results
    (user_present, head_down, etc.) are sent to the backend.
    """

    def __init__(self, camera_index: int = CAMERA_INDEX):
        self.camera_index = camera_index
        self.cap: cv2.VideoCapture | None = None

        # MediaPipe face detection
        self.mp_face_detection = mp.solutions.face_detection
        self.face_detection = self.mp_face_detection.FaceDetection(
            model_selection=0,  # short-range for desk scenario
            min_detection_confidence=FACE_DETECTION_CONFIDENCE,
        )

        # State tracking
        self.calibrated_y_ratio: float | None = None
        self.head_down_start: float | None = None
        self.away_start: float | None = None
        self.looking_away_start: float | None = None
        self.running = False

        # Calibration frame buffer
        self._calib_frames: list[float] = []
        self._calib_start: float | None = None
        self.CALIB_DURATION = 3.0  # seconds

    def start(self):
        """Open camera and start detection loop with recovery."""
        signal.signal(signal.SIGINT, self._handle_shutdown)
        signal.signal(signal.SIGTERM, self._handle_shutdown)

        self._open_camera()
        self.running = True
        logger.info("Camera started — local processing only, no image upload")
        self.run()

    def _open_camera(self) -> bool:
        """Open camera with retry. Returns True on success."""
        for attempt in range(5):
            self.cap = cv2.VideoCapture(self.camera_index)
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)

            if self.cap.isOpened():
                # Reset calibration on reconnect
                self.calibrated_y_ratio = None
                self._calib_frames.clear()
                self._calib_start = None
                return True

            logger.warning(f"Camera open attempt {attempt + 1}/5 failed, retrying...")
            time.sleep(2)

        raise RuntimeError(f"Cannot open camera {self.camera_index} after 5 attempts")

    def stop(self):
        """Release camera resources."""
        self.running = False
        if self.cap:
            self.cap.release()
        cv2.destroyAllWindows()
        logger.info("Camera stopped")

    def _handle_shutdown(self, signum, frame):
        """Graceful shutdown on SIGINT/SIGTERM."""
        logger.info(f"Received signal {signum}, shutting down...")
        self.stop()
        sys.exit(0)

    def run(self):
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
                cv2.putText(
                    frame, "Calibrating — sit naturally",
                    (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2,
                )
            else:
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

            # Show preview
            cv2.imshow("AI Study Lamp — Vision (local)", frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

            # Upload detection result (fire and forget with retry)
            self._upload(detection)

        self.stop()

    def _calibrate(self, detection: DetectionResult):
        """Record face position during initial 3-second calibration."""
        if self._calib_start is None:
            self._calib_start = time.time()

        elapsed = time.time() - self._calib_start
        if detection.user_present:
            self._calib_frames.append(detection.face_y_ratio)

        if elapsed >= self.CALIB_DURATION:
            if self._calib_frames:
                self.calibrated_y_ratio = sum(self._calib_frames) / len(self._calib_frames)
                print(f"Calibrated face Y ratio: {self.calibrated_y_ratio:.3f}")
            else:
                # Fallback
                self.calibrated_y_ratio = HEAD_DOWN_Y_RATIO
                print("Calibration fallback to default")
            self._calib_frames.clear()

    def _analyze(self, results, frame_height: int) -> DetectionResult:
        """Analyze MediaPipe results and return structured detection."""
        now = time.time()

        if results.detections:
            # Face detected — user is present
            detection = results.detections[0]
            bbox = detection.location_data.relative_bounding_box
            face_center_y = bbox.yc  # 0.0 (top) to 1.0 (bottom)
            face_x = bbox.xc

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

            return DetectionResult(
                user_present=True,
                head_down=head_down,
                head_down_duration=head_down_dur,
                away_duration=0.0,
                focus_score=focus_score,
                face_y_ratio=face_center_y,
            )
        else:
            # No face detected
            self.head_down_start = None

            if self.away_start is None:
                self.away_start = now
            away_dur = now - self.away_start

            return DetectionResult(
                user_present=False,
                head_down=False,
                head_down_duration=0.0,
                away_duration=away_dur,
                focus_score=None,
                face_y_ratio=0.0,
            )

    def _upload(self, detection: DetectionResult, max_retries: int = 2):
        """Send structured detection result to backend with retry. No image data."""
        payload = {
            "userPresent": detection.user_present,
            "headDown": detection.head_down,
            "headDownDuration": int(detection.head_down_duration),
            "focusScore": detection.focus_score,
        }

        for attempt in range(max_retries):
            try:
                httpx.post(
                    f"{BACKEND_URL}/api/sensor/vision",
                    json=payload,
                    timeout=2.0,
                )
                return  # success
            except httpx.ConnectError:
                if attempt == max_retries - 1:
                    logger.debug("Backend unreachable, detection continues locally")
            except httpx.ReadTimeout:
                if attempt == max_retries - 1:
                    logger.debug("Upload timeout, skipping")
            except Exception as e:
                if attempt == max_retries - 1:
                    logger.debug(f"Upload failed: {e}")

    def start_headless(self):
        """Run detection without GUI preview (for background/service use)."""
        self._open_camera()
        self.running = True
        logger.info("Camera started (headless) — local processing only")

        consecutive_errors = 0
        while self.running:
            ret, frame = self.cap.read()
            if not ret or frame is None:
                consecutive_errors += 1
                if consecutive_errors >= 10:
                    logger.error("Too many errors, attempting reconnect...")
                    self.cap.release()
                    time.sleep(2)
                    if not self._open_camera():
                        logger.error("Reconnect failed, stopping")
                        self.running = False
                        break
                    consecutive_errors = 0
                time.sleep(0.5)
                continue

            consecutive_errors = 0
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            try:
                results = self.face_detection.process(rgb)
            except Exception:
                continue

            detection = self._analyze(results, frame.shape[0])

            if self.calibrated_y_ratio is None:
                self._calibrate(detection)
            else:
                self._upload(detection)

            # Throttle to ~10 FPS in headless mode
            time.sleep(0.1)

        self.stop()


if __name__ == "__main__":
    detector = VisionDetector()
    try:
        detector.start()
    except KeyboardInterrupt:
        detector.stop()
