"""Face detectors: YuNet (default when its model file is present), Haar fallback.

YuNet is a small neural face detector that ships with OpenCV
(``cv2.FaceDetectorYN``). It is far more accurate than Haar cascades and, unlike
them, also finds the eyes: besides the face box it returns five landmarks (both
eyes, nose, mouth corners), so the eyes are judged where they really are.

Eye state is a **pseudo eye-aspect ratio**: around each eye landmark the darkest
region (lashes, iris, eyelid shadow) is segmented and its height/width taken. An
open eye gives a tall blob, a closed one a thin horizontal line. It is a
heuristic on pixels, not a landmark-based EAR (that needs a 468-point face
mesh model); it is tuned to be forgiving of eyes that are only slightly closed.

The YuNet weights are a 230 KB ONNX file that is **not bundled in the source
tree**; ``python -m photoseder.services.face_models`` downloads and verifies it
once, on request. Nothing is ever downloaded while the app runs. Without the
file, ``default_face_detector`` falls back to Haar cascades (OpenCV 4.x), and to
"no faces" when even those are unavailable (OpenCV 5).
"""

from __future__ import annotations

import threading
from pathlib import Path

import cv2
import numpy as np

from photoseder.domain.models import FaceBox
from photoseder.services.face_models import find_model

#: Longest image side given to YuNet; it works best on small inputs.
YUNET_INPUT_LONG_EDGE = 640
#: Minimum pseudo-EAR (blob height / width) for an eye to count as open.
OPEN_EYE_RATIO = 0.30


def eye_openness(gray: np.ndarray, center: tuple[float, float], face_width: float) -> float:
    """Pseudo eye-aspect ratio around an eye landmark.

    Args:
        gray: Upright grayscale image.
        center: Eye landmark ``(x, y)`` in pixels.
        face_width: Width of the face box in pixels (sets the patch size).

    Returns:
        Height / width of the darkest connected region in the eye patch:
        about 0.1-0.2 for a closed eye, 0.35 and more for an open one;
        ``0.0`` when the patch holds no usable eye region.
    """
    half_w = max(4, int(face_width * 0.20))
    half_h = max(3, int(face_width * 0.13))
    cx, cy = int(round(center[0])), int(round(center[1]))
    top, bottom = max(0, cy - half_h), min(gray.shape[0], cy + half_h)
    left, right = max(0, cx - half_w), min(gray.shape[1], cx + half_w)
    patch = gray[top:bottom, left:right]
    if patch.shape[0] < 6 or patch.shape[1] < 8:
        return 0.0
    patch = cv2.GaussianBlur(patch, (3, 3), 0)
    threshold, _ = cv2.threshold(patch, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    dark = (patch <= threshold).astype(np.uint8)
    count, _, stats, _ = cv2.connectedComponentsWithStats(dark, connectivity=8)
    if count < 2:
        return 0.0
    # The largest dark region that is not just a shadow filling the whole patch.
    best = max(range(1, count), key=lambda i: int(stats[i, cv2.CC_STAT_AREA]))
    width = int(stats[best, cv2.CC_STAT_WIDTH])
    height = int(stats[best, cv2.CC_STAT_HEIGHT])
    if width < 3:
        return 0.0
    return height / width


class YuNetFaceDetector:
    """Face and eye-state detector built on ``cv2.FaceDetectorYN``.

    ``FaceDetectorYN`` objects are not safe for concurrent calls, so each
    thread lazily creates its own.
    """

    name = "YuNet"

    def __init__(
        self,
        model_path: Path,
        *,
        score_threshold: float = 0.7,
        nms_threshold: float = 0.3,
        open_eye_ratio: float = OPEN_EYE_RATIO,
    ) -> None:
        """Configure the detector.

        Args:
            model_path: The ``face_detection_yunet_*.onnx`` file.
            score_threshold: Minimum detection confidence.
            nms_threshold: Overlap threshold for merging detections.
            open_eye_ratio: Pseudo-EAR from which an eye counts as open.
        """
        self._model_path = model_path
        self._score_threshold = score_threshold
        self._nms_threshold = nms_threshold
        self._open_eye_ratio = open_eye_ratio
        self._local = threading.local()

    def _detector(self) -> cv2.FaceDetectorYN:
        detector = getattr(self._local, "detector", None)
        if detector is None:
            detector = cv2.FaceDetectorYN.create(
                str(self._model_path), "", (320, 320), self._score_threshold, self._nms_threshold
            )
            self._local.detector = detector
        return detector

    def detect(self, gray: np.ndarray) -> list[FaceBox]:
        """Detect faces and judge each eye.

        Args:
            gray: Upright grayscale image.

        Returns:
            One :class:`FaceBox` per face, in normalized coordinates, with
            ``eyes_detected`` the number of open eyes (0-2).
        """
        height, width = gray.shape[:2]
        scale = min(1.0, YUNET_INPUT_LONG_EDGE / max(height, width))
        small = (
            cv2.resize(gray, (round(width * scale), round(height * scale)), cv2.INTER_AREA)
            if scale < 1.0
            else gray
        )
        small_h, small_w = small.shape[:2]
        detector = self._detector()
        detector.setInputSize((small_w, small_h))
        _, rows = detector.detect(cv2.cvtColor(small, cv2.COLOR_GRAY2BGR))
        if rows is None:
            return []
        return [face for row in rows if (face := self._to_face(row, small, small_w, small_h))]

    def _to_face(
        self, row: np.ndarray, gray: np.ndarray, width: int, height: int
    ) -> FaceBox | None:
        """Turn one YuNet result row into a face with its open-eye count."""
        x, y, w, h = (float(v) for v in row[0:4])
        if w <= 0 or h <= 0:
            return None
        eyes = [(float(row[4]), float(row[5])), (float(row[6]), float(row[7]))]
        open_eyes = sum(1 for eye in eyes if eye_openness(gray, eye, w) >= self._open_eye_ratio)
        x0, y0 = max(0.0, x), max(0.0, y)
        x1, y1 = min(float(width), x + w), min(float(height), y + h)
        return FaceBox(
            x=x0 / width,
            y=y0 / height,
            width=(x1 - x0) / width,
            height=(y1 - y0) / height,
            eyes_detected=open_eyes,
        )


class NoFaceDetector:
    """Placeholder when no detector can run: every photo has no faces."""

    name = "none"

    def detect(self, gray: np.ndarray) -> list[FaceBox]:
        """Return no faces."""
        return []


def haar_available() -> bool:
    """Whether OpenCV ships the Haar cascade files (OpenCV 4.x does, 5.x does not)."""
    data = getattr(cv2, "data", None)
    directory = getattr(data, "haarcascades", None)
    return bool(directory) and (Path(directory) / "haarcascade_frontalface_default.xml").is_file()


def default_face_detector() -> YuNetFaceDetector | NoFaceDetector | object:
    """Best detector available: YuNet, else Haar cascades, else none."""
    from photoseder.services.analyzer import HaarFaceDetector

    model = find_model()
    if model is not None and hasattr(cv2, "FaceDetectorYN"):
        return YuNetFaceDetector(model)
    if haar_available():
        return HaarFaceDetector()
    return NoFaceDetector()
