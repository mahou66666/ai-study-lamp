"""Unit tests for vision state logic that do not require a camera."""

import threading
import time
from types import SimpleNamespace

import pytest

import vision_detector as vision
from vision_detector import DetectionResult, VisionDetector


def make_detector() -> VisionDetector:
    detector = VisionDetector(initialize_model=False)
    detector.calibrated_y_ratio = 0.4
    detector.calibrated_pitch_angle = 0.0
    return detector


def make_results(
    *,
    xmin: float = 0.3,
    ymin: float = 0.2,
    width: float = 0.2,
    height: float = 0.2,
):
    bbox = SimpleNamespace(
        xmin=xmin,
        ymin=ymin,
        width=width,
        height=height,
    )
    detection = SimpleNamespace(
        location_data=SimpleNamespace(relative_bounding_box=bbox),
        score=[0.91],
    )
    return SimpleNamespace(detections=[detection])


def no_face_results():
    return SimpleNamespace(detections=[])


def mesh_results():
    landmark = SimpleNamespace(x=0.5, y=0.4, z=0.0)
    return SimpleNamespace(
        multi_face_landmarks=[SimpleNamespace(landmark=[landmark])]
    )


def result(
    *,
    present: bool = True,
    head_down: bool = False,
    focus: int | None = 80,
    face_detected: bool = True,
    pitch: float | None = None,
    head_pose_detected: bool = False,
) -> DetectionResult:
    return DetectionResult(
        user_present=present,
        head_down=head_down,
        head_down_duration=0,
        away_duration=0,
        focus_score=focus,
        face_y_ratio=0.4,
        face_detected=face_detected,
        pitch_angle=pitch,
        head_pose_detected=head_pose_detected,
    )


def test_bounding_box_center_uses_min_plus_half_size(monkeypatch):
    detector = make_detector()
    monkeypatch.setattr(vision.time, "time", lambda: 100.0)

    detected = detector._analyze(
        make_results(xmin=0.4, ymin=0.1, width=0.2, height=0.6),
        frame_height=480,
    )

    assert detected.face_y_ratio == pytest.approx(0.4)
    assert detected.focus_score == 100
    assert detected.face_confidence == pytest.approx(0.91)


def test_transient_face_loss_keeps_user_present(monkeypatch):
    detector = make_detector()
    detector._last_detection = result(focus=76)
    detector.away_start = 100.0
    monkeypatch.setattr(vision.time, "time", lambda: 109.9)

    detected = detector._analyze(no_face_results(), frame_height=480)

    assert detected.user_present is True
    assert detected.away_duration == pytest.approx(9.9)
    assert detected.focus_score == 76


def test_face_loss_reaches_away_threshold(monkeypatch):
    detector = make_detector()
    detector._last_detection = result(focus=76)
    detector.away_start = 100.0
    monkeypatch.setattr(vision.time, "time", lambda: 110.0)

    detected = detector._analyze(no_face_results(), frame_height=480)

    assert detected.user_present is False
    assert detected.away_duration == pytest.approx(10.0)
    assert detected.focus_score is None


def test_calibration_uses_median(monkeypatch):
    detector = make_detector()
    detector.calibrated_y_ratio = None
    detector.calibrated_pitch_angle = None
    detector._calib_start = 100.0
    detector._calib_frames = [0.40, 0.41, 0.39, 0.95]
    detector._calib_pitch_frames = [-1.0, 0.0, 1.0, 0.5]
    detector.MIN_CALIBRATION_SAMPLES = 4
    detector.CALIB_DURATION = 3.0
    monkeypatch.setattr(vision.time, "time", lambda: 104.0)

    detector._calibrate(
        result(
            present=True,
            focus=None,
            face_detected=False,
            pitch=0.5,
            head_pose_detected=True,
        )
    )

    assert detector.calibrated_y_ratio == pytest.approx(0.405)
    assert detector.calibrated_pitch_angle == pytest.approx(0.5)


def test_calibration_restarts_after_pose_gap(monkeypatch):
    detector = make_detector()
    detector.calibrated_y_ratio = None
    detector.calibrated_pitch_angle = None
    detector._calib_start = 100.0
    detector._last_calibration_pose_time = 100.0
    detector._calib_frames = [0.4] * 10
    detector._calib_pitch_frames = [1.0] * 10
    monkeypatch.setattr(vision.time, "time", lambda: 100.6)

    detector._calibrate(
        result(present=True, focus=None, face_detected=False)
    )

    assert detector._calib_start is None
    assert detector._calib_frames == []
    assert detector._calib_pitch_frames == []
    assert "Face lost" in detector._calibration_hint


def test_unstable_calibration_is_rejected(monkeypatch):
    detector = make_detector()
    detector.calibrated_y_ratio = None
    detector.calibrated_pitch_angle = None
    detector._calib_start = 100.0
    detector._calib_frames = [0.4] * 4
    detector._calib_pitch_frames = [-8.0, 8.0, -8.0, 8.0]
    detector.MIN_CALIBRATION_SAMPLES = 4
    detector.CALIB_DURATION = 3.0
    detector.CALIBRATION_MAX_PITCH_STDDEV = 3.0
    monkeypatch.setattr(vision.time, "time", lambda: 104.0)

    detector._calibrate(
        result(
            present=True,
            focus=None,
            pitch=8.0,
            head_pose_detected=True,
        )
    )

    assert detector.calibrated_y_ratio is None
    assert detector.calibrated_pitch_angle is None
    assert detector._calib_start is None
    assert "Unstable pitch" in detector._calibration_hint


def test_manual_calibration_reset_clears_baseline_and_head_state():
    detector = make_detector()
    detector.head_down_start = 10.0
    detector._last_head_pose_time = 11.0
    detector._calib_frames = [0.4]
    detector._calib_pitch_frames = [1.0]

    detector._reset_calibration("Manual recalibration - hold still")

    assert detector.calibrated_y_ratio is None
    assert detector.calibrated_pitch_angle is None
    assert detector.head_down_start is None
    assert detector._last_head_pose_time is None
    assert detector._calibration_hint.startswith("Manual")


def test_calibration_waits_for_face_mesh_instead_of_using_fallback(monkeypatch):
    detector = make_detector()
    detector.calibrated_y_ratio = None
    detector.calibrated_pitch_angle = None
    detector._calib_start = 100.0
    detector.CALIB_DURATION = 3.0
    monkeypatch.setattr(vision.time, "time", lambda: 104.0)

    detector._calibrate(
        result(present=True, focus=None, face_detected=False)
    )

    assert detector.calibrated_y_ratio is None
    assert detector.calibrated_pitch_angle is None
    assert detector._calib_frames == []


def test_pitch_delta_triggers_head_down_after_threshold(monkeypatch):
    detector = make_detector()
    clock = [100.0]
    monkeypatch.setattr(vision.time, "time", lambda: clock[0])
    monkeypatch.setattr(
        detector,
        "_estimate_head_pitch",
        lambda *args, **kwargs: 13.0,
    )

    pending = detector._analyze(
        make_results(),
        frame_height=480,
        mesh_results=mesh_results(),
    )
    assert pending.head_down is False
    assert pending.pitch_delta == pytest.approx(13.0)

    clock[0] = 110.0
    detected = detector._analyze(
        make_results(),
        frame_height=480,
        mesh_results=mesh_results(),
    )
    assert detected.head_down is True
    assert detected.head_down_duration == pytest.approx(10.0)


def test_short_face_mesh_loss_keeps_head_down_timer(monkeypatch):
    detector = make_detector()
    detector.head_down_start = 100.0
    detector._last_head_pose_time = 105.0
    detector._last_detection = result(pitch=20.0)
    detector.away_start = 105.0
    monkeypatch.setattr(vision.time, "time", lambda: 106.9)

    detected = detector._analyze(no_face_results(), frame_height=480)

    assert detector.head_down_start == 100.0
    assert detected.user_present is True
    assert detected.head_down_duration == pytest.approx(6.9)


def test_face_mesh_loss_over_grace_resets_head_down_timer(monkeypatch):
    detector = make_detector()
    detector.head_down_start = 100.0
    detector._last_head_pose_time = 105.0
    detector._last_detection = result(pitch=20.0)
    detector.away_start = 105.0
    monkeypatch.setattr(vision.time, "time", lambda: 107.1)

    detected = detector._analyze(no_face_results(), frame_height=480)

    assert detector.head_down_start is None
    assert detected.head_down is False
    assert detected.head_down_duration == 0.0


def test_away_has_priority_over_pending_head_down(monkeypatch):
    detector = make_detector()
    detector.head_down_start = 80.0
    detector._last_head_pose_time = 99.5
    detector._last_detection = result(head_down=True, pitch=20.0)
    detector.away_start = 90.0
    monkeypatch.setattr(vision.time, "time", lambda: 100.0)

    detected = detector._analyze(no_face_results(), frame_height=480)

    assert detected.user_present is False
    assert detected.head_down is False
    assert detected.head_down_duration == 0.0
    assert detector.head_down_start is None


def test_black_frame_is_unusable_and_resets_presence_timers():
    detector = make_detector()
    detector.away_start = 100.0
    detector.head_down_start = 101.0
    detector._last_head_pose_time = 102.0

    black_frame = vision.np.zeros((480, 640, 3), dtype=vision.np.uint8)

    assert detector._is_unusable_frame(black_frame) is True
    detector._reset_presence_timers_for_unusable_frame()
    assert detector.away_start is None
    assert detector.head_down_start is None
    assert detector._last_head_pose_time is None


def test_non_black_frame_remains_available():
    frame = vision.np.full((20, 20, 3), 50, dtype=vision.np.uint8)

    assert VisionDetector._is_unusable_frame(frame) is False


def test_upload_policy_first_result_and_heartbeat():
    detector = make_detector()
    detected = result()

    assert detector._should_upload(detected, now=0.0) is True
    detector._record_upload_attempt(detected, now=0.0)
    assert detector._should_upload(result(), now=1.9) is False
    assert detector._should_upload(result(), now=2.0) is True


def test_upload_policy_state_changes_and_focus_delta():
    detector = make_detector()
    detector._record_upload_attempt(result(focus=80), now=0.0)

    assert detector._should_upload(result(present=False, focus=80), now=0.1) is True
    assert detector._should_upload(result(head_down=True, focus=80), now=0.1) is True
    assert detector._should_upload(result(focus=90), now=0.1) is False
    assert detector._should_upload(result(focus=91), now=0.1) is True


def test_upload_queue_keeps_only_latest_detection():
    detector = make_detector()

    assert detector._enqueue_upload(result(present=True), now=0.0) is True
    assert detector._enqueue_upload(result(present=False), now=0.1) is True

    queued = detector._upload_queue.get_nowait()
    detector._upload_queue.task_done()
    assert queued.user_present is False
    assert detector._upload_queue.empty()


def test_blocked_upload_worker_does_not_block_camera_enqueue(monkeypatch):
    detector = make_detector()
    upload_started = threading.Event()
    release_upload = threading.Event()

    def blocked_upload(_detection):
        upload_started.set()
        release_upload.wait(timeout=2.0)
        return False

    monkeypatch.setattr(detector, "_upload", blocked_upload)
    detector._start_upload_worker()
    try:
        assert detector._enqueue_upload(result(present=True), now=0.0) is True
        assert upload_started.wait(timeout=1.0)

        started = time.perf_counter()
        assert detector._enqueue_upload(result(present=False), now=0.1) is True
        elapsed = time.perf_counter() - started

        assert elapsed < 0.2
        assert detector._upload_queue.qsize() == 1
    finally:
        release_upload.set()
        detector._stop_upload_worker()


def test_upload_throttles_failed_requests(monkeypatch):
    detector = make_detector()
    calls = []

    def fail_post(*args, **kwargs):
        calls.append((args, kwargs))
        raise vision.httpx.ConnectError("offline")

    monkeypatch.setattr(vision.httpx, "post", fail_post)

    assert detector._upload(result(), max_retries=1, now=0.0) is False
    assert detector._upload(result(), max_retries=1, now=0.1) is False
    assert len(calls) == 1


def test_upload_uses_frozen_four_field_payload(monkeypatch):
    detector = make_detector()
    captured = {}

    class Response:
        def raise_for_status(self):
            return None

    def capture_post(url, json, timeout):
        captured.update({"url": url, "json": json, "timeout": timeout})
        return Response()

    monkeypatch.setattr(vision.httpx, "post", capture_post)

    uploaded = detector._upload(
        DetectionResult(
            user_present=False,
            head_down=False,
            head_down_duration=-1,
            away_duration=10,
            focus_score=None,
            face_y_ratio=0,
            face_detected=False,
        ),
        max_retries=1,
        now=0.0,
    )

    assert uploaded is True
    assert captured["json"] == {
        "userPresent": False,
        "headDown": False,
        "headDownDuration": 0,
        "focusScore": 0,
    }
