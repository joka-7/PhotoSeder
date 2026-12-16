"""Find what is wrong with a photo, so the screen can show it on the picture.

The analyzer already measures everything; this module only turns those
measurements into a short list of named problems (blurry, too dark, eyes that
look closed ...).
"""

from __future__ import annotations

from enum import StrEnum

from photoseder.domain.enums import RejectionCategory
from photoseder.domain.models import AnalysisConfig, PhotoItem
from photoseder.services.analyzer import describe_exposure_problem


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


def closed_eye_faces(photo: PhotoItem, config: AnalysisConfig) -> list[int]:
    """Indexes of faces whose eyes look closed, judged by the user's settings.

    Only faces covering at least ``config.eyes_check_min_face`` of the photo
    are judged (``0`` = never). A face counts when no eye was found, or, with
    ``eyes_check_strict``, when fewer than two were found.
    """
    if config.eyes_check_min_face <= 0:
        return []
    needed = 2 if config.eyes_check_strict else 1
    return [
        index
        for index, face in enumerate(photo.metrics.faces)
        if face.area_ratio >= config.eyes_check_min_face and face.eyes_detected < needed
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
    if closed_eye_faces(photo, config):
        problems.append(Problem.CLOSED_EYES)
    if photo.print_size is None:
        problems.append(Problem.LOW_RES)
    return problems
