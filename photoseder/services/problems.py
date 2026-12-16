"""Find what is wrong with a photo, so the screen can show it on the picture.

The analyzer already measures everything; this module only turns those
measurements into a short list of named problems (blurry, too dark, eyes that
look closed ...) and marks the affected faces on a thumbnail.
"""

from __future__ import annotations

import io
from enum import StrEnum

from PIL import Image, ImageDraw

from photoseder.domain.enums import RejectionCategory
from photoseder.domain.models import AnalysisConfig, PhotoItem
from photoseder.services.analyzer import describe_exposure_problem

_MIN_FACE_AREA = 0.004
"""Faces smaller than this share of the frame are too small to judge the eyes."""
_BOX_COLOR = (220, 38, 38)


class Problem(StrEnum):
    """A named defect of a photo."""

    BLURRY = "blurry"
    OVEREXPOSED = "overexposed"
    UNDEREXPOSED = "underexposed"
    LOW_CONTRAST = "low_contrast"
    CLOSED_EYES = "closed_eyes"
    REPEAT = "repeat"
    LOW_RES = "low_res"

    @property
    def is_serious(self) -> bool:
        """Serious problems lead to rejection; the others are only warnings."""
        return self in (
            Problem.BLURRY,
            Problem.OVEREXPOSED,
            Problem.UNDEREXPOSED,
            Problem.LOW_CONTRAST,
            Problem.REPEAT,
        )


def closed_eye_faces(photo: PhotoItem) -> list[int]:
    """Indexes of faces in which no eyes were found (probably closed)."""
    return [
        index
        for index, face in enumerate(photo.metrics.faces)
        if face.eyes_detected == 0 and face.area_ratio >= _MIN_FACE_AREA
    ]


def detect_problems(photo: PhotoItem, config: AnalysisConfig) -> list[Problem]:
    """List the problems of a photo, most serious first."""
    metrics = photo.metrics
    problems: list[Problem] = []
    if metrics.exposure < config.exposure_gate:
        problems.append(
            {
                "Overexposed": Problem.OVEREXPOSED,
                "Underexposed": Problem.UNDEREXPOSED,
            }.get(describe_exposure_problem(metrics), Problem.LOW_CONTRAST)
        )
    if metrics.laplacian_variance < config.blur_threshold:
        problems.append(Problem.BLURRY)
    if photo.rejection_category is RejectionCategory.DUPLICATE:
        problems.append(Problem.REPEAT)
    if closed_eye_faces(photo):
        problems.append(Problem.CLOSED_EYES)
    if photo.print_size is None:
        problems.append(Problem.LOW_RES)
    return problems


def mark_problem_faces(thumbnail: bytes, photo: PhotoItem) -> bytes:
    """Draw a red frame around every face whose eyes look closed.

    Args:
        thumbnail: JPEG bytes of the upright thumbnail.
        photo: Photo the thumbnail belongs to (supplies the face boxes).

    Returns:
        JPEG bytes; the input unchanged when no face needs a frame.
    """
    indexes = closed_eye_faces(photo)
    if not indexes:
        return thumbnail
    with Image.open(io.BytesIO(thumbnail)) as opened:
        image = opened.convert("RGB")
    draw = ImageDraw.Draw(image)
    width, height = image.size
    line = max(2, round(max(width, height) / 160))
    for index in indexes:
        face = photo.metrics.faces[index]
        left, top = face.x * width, face.y * height
        draw.rectangle(
            (left, top, left + face.width * width, top + face.height * height),
            outline=_BOX_COLOR,
            width=line,
        )
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=85)
    return buffer.getvalue()
