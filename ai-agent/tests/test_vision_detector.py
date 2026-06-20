"""Unit tests for vision state logic that do not require a camera."""

from types import SimpleNamespace

import pytest

import vision_detector as vision
from vision_detector import DetectionResult, VisionDetector


def make_detector() -> VisionDetector:
    detector = VisionDetector(initialize_model=False)
    detector.calibrated_y_ratio = 0.4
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
    )
    return SimpleNamespace(detections=[detection])


def no_face_results():
    return SimpleNamespace(detections=[])


def result(
    *,
    present: bool = True,
    head_down: bool = False,
    focus: int | None = 80,
    face_detected: bool = True,
) -> DetectionResult:
    return DetectionResult(
        user_present=present,
        head_down=head_down,
        head_down_duration=0,
        away_duration=0,
        focus_score=focus,
        face_y_ratio=0.4,
        face_detected=face_detected,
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
    detector._calib_start = 100.0
    detector._calib_frames = [0.40, 0.41, 0.39, 0.95]
    detector.CALIB_DURATION = 3.0
    monkeypatch.setattr(vision.time, "time", lambda: 104.0)

    detector._calibrate(result(present=False, focus=None, face_detected=False))

    assert detector.calibrated_y_ratio == pytest.approx(0.405)


def test_calibration_ignores_tolerated_no_face_state(monkeypatch):
    detector = make_detector()
    detector.calibrated_y_ratio = None
    detector._calib_start = 100.0
    detector.CALIB_DURATION = 3.0
    monkeypatch.setattr(vision.time, "time", lambda: 104.0)

    detector._calibrate(
        result(present=True, focus=None, face_detected=False)
    )

    assert detector.calibrated_y_ratio == vision.HEAD_DOWN_Y_RATIO
    assert detector._calib_frames == []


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
