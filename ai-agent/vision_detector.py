"""
Vision Detection Module — Local Processing Only.

All visual processing happens on the laptop. No image data is ever uploaded.
Only structured detection results (booleans, durations) are sent to the backend.

Detection tasks:
  1. User presence (face detected → user at desk)
  2. Away detection (no face for N seconds → user left)
  3. Head-down detection (Face Mesh pitch exceeds calibrated threshold)
  4. Focus estimation (face orientation vs screen direction)
"""

from __future__ import annotations

import argparse
import logging
import queue
import signal
import statistics
import sys
import threading
import time
from dataclasses import dataclass

import httpx
import numpy as np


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
    FACE_DETECTION_CONFIDENCE, FACE_MESH_CONFIDENCE,
    HEAD_DOWN_PITCH_DELTA_DEGREES, HEAD_POSE_LOSS_GRACE_SECONDS,
    CALIBRATION_DURATION_SECONDS, CALIBRATION_MIN_SAMPLES,
    CALIBRATION_MAX_GAP_SECONDS, CALIBRATION_MAX_PITCH_STDDEV,
    VISION_HEARTBEAT_SECONDS, FOCUS_SCORE_UPLOAD_DELTA,
    BLACK_FRAME_MEAN_THRESHOLD, BLACK_FRAME_MAX_THRESHOLD,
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
    pitch_angle: float | None = None  # calibrated head-pose input; never uploaded
    pitch_delta: float | None = None  # positive means downward from calibration
    face_confidence: float | None = None  # FaceDetection confidence; never uploaded
    head_pose_detected: bool = False  # Face Mesh landmarks available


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
        self.mp_face_mesh = None
        self.face_mesh = None
        if initialize_model:
            self._initialize_model()

        # State tracking
        self.calibrated_y_ratio: float | None = None
        self.calibrated_pitch_angle: float | None = None
        self.head_down_start: float | None = None
        self._last_head_pose_time: float | None = None
        self.away_start: float | None = None
        self.looking_away_start: float | None = None
        self._last_detection: DetectionResult | None = None
        self.running = False

        # Calibration frame buffer
        self._calib_frames: list[float] = []
        self._calib_pitch_frames: list[float] = []
        self._calib_start: float | None = None
        self._last_calibration_pose_time: float | None = None
        self._calibration_hint = "Sit naturally and hold still"
        self.CALIB_DURATION = CALIBRATION_DURATION_SECONDS
        self.MIN_CALIBRATION_SAMPLES = CALIBRATION_MIN_SAMPLES
        self.CALIBRATION_MAX_GAP = CALIBRATION_MAX_GAP_SECONDS
        self.CALIBRATION_MAX_PITCH_STDDEV = CALIBRATION_MAX_PITCH_STDDEV

        # Upload throttling state
        self._last_uploaded_result: DetectionResult | None = None
        self._last_upload_time: float | None = None
        self._upload_queue: queue.Queue[DetectionResult] = queue.Queue(maxsize=1)
        self._upload_stop_event = threading.Event()
        self._upload_thread: threading.Thread | None = None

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
        self.mp_face_mesh = mp.solutions.face_mesh
        self.face_mesh = self.mp_face_mesh.FaceMesh(
            static_image_mode=False,
            max_num_faces=1,
            refine_landmarks=False,
            min_detection_confidence=FACE_MESH_CONFIDENCE,
            min_tracking_confidence=FACE_MESH_CONFIDENCE,
        )

    def start(self, debug: bool = False):
        """Open camera and start detection loop with recovery."""
        if self.face_detection is None or self.face_mesh is None:
            self._initialize_model()
        signal.signal(signal.SIGINT, self._handle_shutdown)
        signal.signal(signal.SIGTERM, self._handle_shutdown)

        self._open_camera()
        self._start_upload_worker()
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
                self._reset_calibration("Camera reconnected - hold still")
                self.away_start = None
                self._last_detection = None
                return True

            logger.warning(f"Camera open attempt {attempt + 1}/5 failed, retrying...")
            time.sleep(2)

        raise RuntimeError(f"Cannot open camera {self.camera_index} after 5 attempts")

    def stop(self):
        """Release camera resources."""
        self.running = False
        self._stop_upload_worker()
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
        consecutive_unusable_frames = 0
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

            if self._is_unusable_frame(frame):
                consecutive_unusable_frames += 1
                self._reset_presence_timers_for_unusable_frame()
                if consecutive_unusable_frames == 1:
                    logger.warning(
                        "Camera returned an unusable black frame; "
                        "presence upload is paused"
                    )
                if debug:
                    cv2.putText(
                        frame,
                        "Camera frame unavailable",
                        (30, 60),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.8,
                        (0, 0, 255),
                        2,
                    )
                    cv2.putText(
                        frame,
                        "Check camera index or privacy shutter",
                        (30, 100),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.55,
                        (255, 255, 255),
                        2,
                    )
                    cv2.imshow("AI Study Lamp - Vision (local)", frame)
                    key = cv2.waitKey(1) & 0xFF
                    if key == ord("q"):
                        break
                time.sleep(0.1)
                continue

            if consecutive_unusable_frames:
                logger.info("Camera frames recovered")
                consecutive_unusable_frames = 0

            # Convert BGR to RGB for MediaPipe
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            try:
                face_results = self.face_detection.process(rgb)
                mesh_results = self.face_mesh.process(rgb)
            except Exception as e:
                logger.error(f"MediaPipe processing error: {e}")
                continue

            detection = self._analyze(
                face_results,
                frame_height=frame.shape[0],
                frame_width=frame.shape[1],
                mesh_results=mesh_results,
            )

            # Calibration phase
            if self.calibrated_y_ratio is None:
                self._calibrate(detection)
                if debug:
                    cv2.putText(
                        frame,
                        (
                            "Calibrating "
                            f"({len(self._calib_pitch_frames)}/{self.MIN_CALIBRATION_SAMPLES})"
                        ),
                        (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2,
                    )
                    cv2.putText(
                        frame, self._calibration_hint,
                        (50, 85), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2,
                    )
                    cv2.putText(
                        frame, "Press R to recalibrate, Q to quit",
                        (50, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (220, 220, 220), 2,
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
                pitch_text = (
                    f"Pitch: {detection.pitch_angle:.1f} deg"
                    if detection.pitch_angle is not None
                    else "Pitch: --"
                )
                if detection.pitch_delta is not None:
                    pitch_text += f"  down delta: {detection.pitch_delta:.1f}"
                cv2.putText(
                    frame, pitch_text,
                    (50, 130), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2,
                )
                cv2.putText(
                    frame,
                    (
                        f"Head-down: {detection.head_down_duration:.1f}/"
                        f"{HEAD_DOWN_THRESHOLD_SECONDS:.0f}s"
                    ),
                    (50, 165), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 165, 255), 2,
                )
                confidence_text = (
                    f"{detection.face_confidence:.2f}"
                    if detection.face_confidence is not None
                    else "--"
                )
                cv2.putText(
                    frame, f"Face conf: {confidence_text}",
                    (50, 200), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2,
                )

            if debug:
                cv2.imshow("AI Study Lamp — Vision (local)", frame)
                key = cv2.waitKey(1) & 0xFF
                if key == ord('q'):
                    break
                if key in (ord('r'), ord('R')):
                    self._reset_calibration("Manual recalibration - hold still")
                    logger.info("Manual recalibration requested")
                    continue

            # Network I/O runs in a background worker so backend failures
            # cannot block camera capture or the OpenCV event loop.
            self._enqueue_upload(detection)

            if not debug:
                time.sleep(0.1)

        self.stop()

    @staticmethod
    def _is_unusable_frame(frame) -> bool:
        """Detect frames that are technically readable but contain no image."""
        if frame is None or getattr(frame, "size", 0) == 0:
            return True
        return (
            float(np.mean(frame)) <= BLACK_FRAME_MEAN_THRESHOLD
            and int(np.max(frame)) <= BLACK_FRAME_MAX_THRESHOLD
        )

    def _reset_presence_timers_for_unusable_frame(self):
        """A camera fault must not advance away or posture timers."""
        self.away_start = None
        self.head_down_start = None
        self._last_head_pose_time = None

    def _calibrate(self, detection: DetectionResult):
        """Record stable face position and pitch during initial calibration."""
        now = time.time()
        if not detection.head_pose_detected or detection.pitch_angle is None:
            if (
                self._calib_start is not None
                and self._last_calibration_pose_time is not None
                and now - self._last_calibration_pose_time
                > self.CALIBRATION_MAX_GAP
            ):
                self._reset_calibration(
                    "Face lost during calibration - look at camera and hold still"
                )
                logger.warning(
                    "Calibration restarted: head pose missing for more than %.1fs",
                    self.CALIBRATION_MAX_GAP,
                )
            return

        if self._calib_start is None:
            self._calib_start = now

        self._last_calibration_pose_time = now
        elapsed = now - self._calib_start
        if detection.face_detected:
            self._calib_frames.append(detection.face_y_ratio)
        self._calib_pitch_frames.append(detection.pitch_angle)

        if elapsed >= self.CALIB_DURATION:
            enough_samples = (
                len(self._calib_frames) >= self.MIN_CALIBRATION_SAMPLES
                and len(self._calib_pitch_frames) >= self.MIN_CALIBRATION_SAMPLES
            )
            pitch_stddev = (
                statistics.pstdev(self._calib_pitch_frames)
                if len(self._calib_pitch_frames) >= 2
                else float("inf")
            )
            stable = pitch_stddev <= self.CALIBRATION_MAX_PITCH_STDDEV
            if enough_samples and stable:
                self.calibrated_y_ratio = statistics.median(self._calib_frames)
                self.calibrated_pitch_angle = statistics.median(self._calib_pitch_frames)
                self._calibration_hint = "Calibration complete"
                logger.info(
                    "Calibration complete: face Y %.3f, pitch %.1f deg, stddev %.2f",
                    self.calibrated_y_ratio,
                    self.calibrated_pitch_angle,
                    pitch_stddev,
                )
            else:
                reason = (
                    f"Unstable pitch (stddev {pitch_stddev:.1f} deg) - hold still"
                    if enough_samples
                    else (
                        f"Only {len(self._calib_pitch_frames)} valid samples - "
                        "look at camera"
                    )
                )
                logger.warning(
                    "Calibration rejected: %s",
                    reason,
                )
                self._reset_calibration(reason)
                return
            self._calib_frames.clear()
            self._calib_pitch_frames.clear()
            self._calib_start = None
            self._last_calibration_pose_time = None

    def _reset_calibration(self, hint: str = "Sit naturally and hold still"):
        """Clear the current baseline and all state derived from it."""
        self.calibrated_y_ratio = None
        self.calibrated_pitch_angle = None
        self._calib_frames.clear()
        self._calib_pitch_frames.clear()
        self._calib_start = None
        self._last_calibration_pose_time = None
        self._calibration_hint = hint
        self.head_down_start = None
        self._last_head_pose_time = None

    @staticmethod
    def _normalized_angle_delta(current: float, reference: float) -> float:
        """Return signed current-reference delta in the [-180, 180] range."""
        return (current - reference + 180.0) % 360.0 - 180.0

    @staticmethod
    def _mesh_landmarks(mesh_results):
        faces = getattr(mesh_results, "multi_face_landmarks", None)
        if not faces:
            return None
        return faces[0].landmark

    def _estimate_head_pitch(
        self,
        mesh_results,
        frame_width: int,
        frame_height: int,
    ) -> float | None:
        """Estimate pitch in degrees from six Face Mesh points using solvePnP."""
        landmarks = self._mesh_landmarks(mesh_results)
        if landmarks is None:
            return None

        # Nose, chin, eye corners and mouth corners.
        indices = (1, 152, 33, 263, 61, 291)
        image_points = np.array(
            [
                (
                    landmarks[index].x * frame_width,
                    landmarks[index].y * frame_height,
                )
                for index in indices
            ],
            dtype=np.float64,
        )
        if not np.isfinite(image_points).all():
            return None
        model_points = np.array(
            [
                (0.0, 0.0, 0.0),
                (0.0, 63.6, 12.5),
                (-43.3, -32.7, 26.0),
                (43.3, -32.7, 26.0),
                (-28.9, 28.9, 24.1),
                (28.9, 28.9, 24.1),
            ],
            dtype=np.float64,
        )
        focal_length = float(frame_width)
        camera_matrix = np.array(
            [
                [focal_length, 0.0, frame_width / 2.0],
                [0.0, focal_length, frame_height / 2.0],
                [0.0, 0.0, 1.0],
            ],
            dtype=np.float64,
        )
        try:
            success, rotation_vector, _ = cv2.solvePnP(
                model_points,
                image_points,
                camera_matrix,
                np.zeros((4, 1), dtype=np.float64),
                flags=cv2.SOLVEPNP_ITERATIVE,
            )
        except cv2.error:
            return None
        if not success:
            return None

        rotation_matrix, _ = cv2.Rodrigues(rotation_vector)
        angles = cv2.RQDecomp3x3(rotation_matrix)[0]
        return float(angles[0])

    @staticmethod
    def _face_confidence(face_results) -> float | None:
        detections = getattr(face_results, "detections", None)
        if not detections:
            return None
        scores = getattr(detections[0], "score", None)
        if not scores:
            return None
        return float(scores[0])

    def _head_down_state(
        self,
        pitch_angle: float | None,
        now: float,
    ) -> tuple[bool, float, float | None]:
        """Update pitch state while tolerating brief landmark loss."""
        pitch_delta = None
        if pitch_angle is not None and self.calibrated_pitch_angle is not None:
            self._last_head_pose_time = now
            # With image Y pointing down, nodding down increases pitch.
            pitch_delta = self._normalized_angle_delta(
                pitch_angle,
                self.calibrated_pitch_angle,
            )
            if pitch_delta >= HEAD_DOWN_PITCH_DELTA_DEGREES:
                if self.head_down_start is None:
                    self.head_down_start = now
            else:
                self.head_down_start = None
        elif (
            self.head_down_start is not None
            and self._last_head_pose_time is not None
            and now - self._last_head_pose_time > HEAD_POSE_LOSS_GRACE_SECONDS
        ):
            self.head_down_start = None

        duration = (
            max(0.0, now - self.head_down_start)
            if self.head_down_start is not None
            else 0.0
        )
        head_down = duration >= HEAD_DOWN_THRESHOLD_SECONDS
        return head_down, duration, pitch_delta

    def _analyze(
        self,
        results,
        frame_height: int,
        frame_width: int = CAMERA_WIDTH,
        mesh_results=None,
    ) -> DetectionResult:
        """Fuse FaceDetection presence and Face Mesh head pose."""
        now = time.time()
        landmarks = self._mesh_landmarks(mesh_results)
        face_detection_found = bool(getattr(results, "detections", None))
        head_pose_found = landmarks is not None
        presence_detected = face_detection_found or head_pose_found
        confidence = self._face_confidence(results)
        pitch_angle = self._estimate_head_pitch(
            mesh_results,
            frame_width,
            frame_height,
        )

        if presence_detected:
            # FaceDetection remains primary; Face Mesh bridges steep head poses.
            face_center_y = 0.0
            face_x = 0.5
            if face_detection_found:
                detection = results.detections[0]
                bbox = detection.location_data.relative_bounding_box
                face_center_y = bbox.ymin + bbox.height / 2
                face_x = bbox.xmin + bbox.width / 2
            elif landmarks is not None:
                xs = [landmark.x for landmark in landmarks]
                ys = [landmark.y for landmark in landmarks]
                face_x = (min(xs) + max(xs)) / 2
                face_center_y = (min(ys) + max(ys)) / 2

            self.away_start = None
            head_down, head_down_dur, pitch_delta = self._head_down_state(
                pitch_angle,
                now,
            )

            focus_score = None
            if self.calibrated_y_ratio is not None:
                horizontal_dev = abs(face_x - 0.5)
                vertical_dev = abs(face_center_y - self.calibrated_y_ratio)
                focus_score = max(
                    0,
                    100 - int(horizontal_dev * 200 + vertical_dev * 150),
                )

            result = DetectionResult(
                user_present=True,
                head_down=head_down,
                head_down_duration=head_down_dur,
                away_duration=0.0,
                focus_score=focus_score,
                face_y_ratio=face_center_y,
                face_detected=presence_detected,
                pitch_angle=pitch_angle,
                pitch_delta=pitch_delta,
                face_confidence=confidence,
                head_pose_detected=head_pose_found,
            )
            self._last_detection = result
            return result
        else:
            # No face evidence. Keep a pending head-down timer for a brief gap.
            head_down, head_down_dur, pitch_delta = self._head_down_state(None, now)

            if self.away_start is None:
                self.away_start = now
            away_dur = now - self.away_start

            # Away has final priority at the configured threshold.
            user_present = away_dur < AWAY_THRESHOLD_SECONDS
            if not user_present:
                self.head_down_start = None
                head_down = False
                head_down_dur = 0.0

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
            last_pitch = (
                self._last_detection.pitch_angle
                if user_present and self._last_detection is not None
                else None
            )
            result = DetectionResult(
                user_present=user_present,
                head_down=head_down,
                head_down_duration=head_down_dur,
                away_duration=away_dur,
                focus_score=last_focus_score,
                face_y_ratio=last_face_y,
                face_detected=False,
                pitch_angle=last_pitch,
                pitch_delta=pitch_delta,
                face_confidence=None,
                head_pose_detected=False,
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

    def _start_upload_worker(self):
        """Start one daemon worker for backend uploads."""
        if self._upload_thread is not None and self._upload_thread.is_alive():
            return

        self._upload_stop_event = threading.Event()
        self._drain_upload_queue()
        self._upload_thread = threading.Thread(
            target=self._upload_worker,
            args=(self._upload_stop_event,),
            name="vision-uploader",
            daemon=True,
        )
        self._upload_thread.start()

    def _stop_upload_worker(self):
        """Signal the uploader to stop without waiting on network timeouts."""
        self._upload_stop_event.set()
        self._drain_upload_queue()
        thread = self._upload_thread
        if (
            thread is not None
            and thread.is_alive()
            and thread is not threading.current_thread()
        ):
            thread.join(timeout=0.2)

    def _drain_upload_queue(self):
        while True:
            try:
                self._upload_queue.get_nowait()
                self._upload_queue.task_done()
            except queue.Empty:
                return

    def _enqueue_upload(
        self,
        detection: DetectionResult,
        now: float | None = None,
    ) -> bool:
        """Queue the latest result without ever blocking the camera thread."""
        now = time.time() if now is None else now
        if not self._should_upload(detection, now):
            return False

        queued = DetectionResult(**vars(detection))
        try:
            self._upload_queue.put_nowait(queued)
        except queue.Full:
            # The backend is slower than the camera. Drop stale state and keep
            # only the latest result so requests cannot accumulate.
            try:
                self._upload_queue.get_nowait()
                self._upload_queue.task_done()
            except queue.Empty:
                pass
            try:
                self._upload_queue.put_nowait(queued)
            except queue.Full:
                return False
        return True

    def _upload_worker(self, stop_event: threading.Event):
        """Consume queued results; all blocking HTTP work stays in this thread."""
        while not stop_event.is_set():
            try:
                detection = self._upload_queue.get(timeout=0.2)
            except queue.Empty:
                continue

            try:
                if not stop_event.is_set():
                    self._upload(detection)
            except Exception:
                logger.exception("Unexpected vision upload worker error")
            finally:
                self._upload_queue.task_done()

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
