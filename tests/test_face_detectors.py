"""YuNet detector wiring, pseudo eye-aspect-ratio and the safe model lookup."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest

from photoseder.services import face_detectors, face_models
from photoseder.services.analyzer import HaarFaceDetector, OpenCvImageAnalyzer
from photoseder.services.face_detectors import (
    NoFaceDetector,
    YuNetFaceDetector,
    default_face_detector,
    eye_openness,
)


def drawn_eye(*, open_eye: bool) -> np.ndarray:
    """A 160x120 grayscale picture of a single eye, open or closed."""
    image = np.full((120, 160), 175, np.uint8)
    center = (80, 60)
    if open_eye:
        cv2.ellipse(image, center, (22, 10), 0, 0, 360, 235, -1)
        cv2.ellipse(image, center, (22, 10), 0, 0, 360, 70, 2)
        cv2.circle(image, center, 8, 40, -1)
        cv2.ellipse(image, (80, 48), (24, 4), 0, 0, 360, 90, -1)
    else:
        cv2.ellipse(image, center, (22, 4), 0, 0, 180, 45, 3)
    return cv2.GaussianBlur(image, (3, 3), 0)


def test_open_eye_scores_higher_than_a_closed_one() -> None:
    # Arrange / Act
    open_ratio = eye_openness(drawn_eye(open_eye=True), (80, 60), 100)
    closed_ratio = eye_openness(drawn_eye(open_eye=False), (80, 60), 100)
    # Assert
    assert open_ratio >= face_detectors.OPEN_EYE_RATIO > closed_ratio


def test_eye_openness_is_zero_for_a_landmark_at_the_edge_of_the_image() -> None:
    assert eye_openness(np.full((50, 50), 128, np.uint8), (0, 0), 100) == 0.0


class StubYuNet:
    """Stands in for ``cv2.FaceDetectorYN`` with one scripted detection."""

    def __init__(self, rows: np.ndarray | None) -> None:
        self.rows = rows
        self.input_size: tuple[int, int] | None = None

    def setInputSize(self, size: tuple[int, int]) -> None:  # noqa: N802 - OpenCV's name
        self.input_size = size

    def detect(self, image: np.ndarray) -> tuple[int, np.ndarray | None]:
        assert image.ndim == 3 and image.shape[2] == 3  # YuNet wants colour input
        return 1, self.rows


def yunet_with(monkeypatch: pytest.MonkeyPatch, rows: np.ndarray | None) -> YuNetFaceDetector:
    stub = StubYuNet(rows)
    monkeypatch.setattr(cv2.FaceDetectorYN, "create", staticmethod(lambda *a, **k: stub))
    return YuNetFaceDetector(Path("unused.onnx"))


def test_yunet_rows_become_normalized_faces_with_open_eye_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: a 200x200 picture holding one open eye and one closed eye
    image = np.full((200, 200), 175, np.uint8)
    image[40:160, 20:100] = drawn_eye(open_eye=True)[0:120, 40:120]  # open eye near (60, 100)
    image[40:160, 100:180] = drawn_eye(open_eye=False)[0:120, 40:120]  # closed eye near (140, 100)
    row = np.array([[40, 50, 120, 120, 60, 100, 140, 100, 100, 130, 80, 150, 120, 150, 0.99]])
    detector = yunet_with(monkeypatch, row)
    # Act
    faces = detector.detect(image)
    # Assert
    assert len(faces) == 1
    face = faces[0]
    assert (face.x, face.y, face.width, face.height) == (0.2, 0.25, 0.6, 0.6)
    assert face.eyes_detected == 1


def test_no_detection_gives_no_faces(monkeypatch: pytest.MonkeyPatch) -> None:
    detector = yunet_with(monkeypatch, None)
    assert detector.detect(np.zeros((100, 100), np.uint8)) == []


def test_box_is_clipped_to_the_image(monkeypatch: pytest.MonkeyPatch) -> None:
    row = np.array([[-20, -10, 80, 80, 10, 20, 40, 20, 30, 40, 20, 60, 40, 60, 0.9]])
    detector = yunet_with(monkeypatch, row)
    face = detector.detect(np.full((100, 100), 128, np.uint8))[0]
    assert face.x == 0.0 and face.y == 0.0 and face.width == 0.6 and face.height == 0.7


# ------------------------------------------------------------ default choice


def test_default_is_yunet_when_the_model_is_present(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(face_detectors, "find_model", lambda: Path("model.onnx"))
    assert isinstance(default_face_detector(), YuNetFaceDetector)


def test_default_falls_back_to_haar_then_to_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(face_detectors, "find_model", lambda: None)
    monkeypatch.setattr(face_detectors, "haar_available", lambda: True)
    assert isinstance(default_face_detector(), HaarFaceDetector)
    monkeypatch.setattr(face_detectors, "haar_available", lambda: False)
    assert isinstance(default_face_detector(), NoFaceDetector)


def test_installed_opencv_ships_the_haar_fallback() -> None:
    # OpenCV 5 dropped the Haar cascades; without them and without the YuNet
    # model the app finds no faces at all, so the dependency pin must hold.
    assert face_detectors.haar_available()


def test_analyzer_works_without_any_detector(
    tmp_path: Path, make_photo: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange: e.g. OpenCV 5 without the YuNet file
    make_photo("a.jpg", seed=1)
    # Act
    photo = OpenCvImageAnalyzer(face_detector=NoFaceDetector()).analyze(tmp_path, "a.jpg")
    # Assert
    assert photo.metrics.faces == [] and photo.metrics.eyes_open == 1.0


# -------------------------------------------------------------- model lookup


def test_a_wrong_file_is_never_accepted_as_the_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    fake = tmp_path / face_models.MODEL_NAME
    fake.write_bytes(b"not a model")
    monkeypatch.setenv(face_models.ENV_VARIABLE, str(fake))
    monkeypatch.setattr(face_models, "user_model_dir", lambda: tmp_path / "nowhere")
    # Act / Assert
    assert not face_models.is_valid_model(fake)
    assert face_models.find_model() is None


def test_a_matching_file_is_found_through_the_environment_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    data = b"pretend model bytes"
    good = tmp_path / "m.onnx"
    good.write_bytes(data)
    monkeypatch.setattr(face_models, "MODEL_SIZE", len(data))
    monkeypatch.setattr(face_models, "MODEL_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setenv(face_models.ENV_VARIABLE, str(good))
    # Act / Assert
    assert face_models.find_model() == good


def test_download_verifies_before_saving(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    monkeypatch.setattr(
        face_models.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b"tampered")
    )
    target = tmp_path / "models" / "m.onnx"
    # Act / Assert
    with pytest.raises(ValueError):
        face_models.download_model(target)
    assert not target.exists()

    data = b"genuine"
    monkeypatch.setattr(face_models, "MODEL_SIZE", len(data))
    monkeypatch.setattr(face_models, "MODEL_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(face_models.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(data))
    assert face_models.download_model(target).read_bytes() == data
