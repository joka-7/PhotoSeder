"""Pure helpers that turn "how big should the album be" into photo counts.

The user decides how many pages the book has and how many photos sit on a
page; everything here is arithmetic and ranking over already scored photos, so
it needs no disk access and is trivial to test.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from photoseder.domain.enums import RejectionCategory
from photoseder.domain.models import PhotoItem

MAX_ALBUM_PAGES = 400
MAX_PHOTOS_PER_PAGE = 12
_CROWDING_WEIGHT = 0.02  # score points a photo loses per extra photo in its event


class FitStatus(StrEnum):
    """How the current selection compares with the album goal."""

    SHORT = "short"
    FIT = "fit"
    OVER = "over"


@dataclass(frozen=True, slots=True)
class AlbumGoal:
    """The size the user wants the album to have.

    Attributes:
        pages: Number of content pages (cover and closing page not counted).
        photos_per_page: Typical number of photos on a page (1-4).
    """

    pages: int
    photos_per_page: int

    def __post_init__(self) -> None:
        """Reject sizes that cannot be laid out."""
        if not 1 <= self.pages <= MAX_ALBUM_PAGES:
            raise ValueError(f"pages must be between 1 and {MAX_ALBUM_PAGES}")
        if not 1 <= self.photos_per_page <= MAX_PHOTOS_PER_PAGE:
            raise ValueError(f"photos per page must be between 1 and {MAX_PHOTOS_PER_PAGE}")

    @property
    def target_photos(self) -> int:
        """How many photos fill the album: pages times photos per page."""
        return self.pages * self.photos_per_page

    def to_dict(self) -> dict[str, int]:
        """Serialize for the project state."""
        return {"pages": self.pages, "photos_per_page": self.photos_per_page}

    @classmethod
    def from_dict(cls, data: dict[str, int]) -> AlbumGoal | None:
        """Read a stored goal; ``None`` when absent or no longer valid."""
        try:
            return cls(int(data["pages"]), int(data["photos_per_page"]))
        except (KeyError, TypeError, ValueError):
            return None


@dataclass(frozen=True, slots=True)
class AlbumFit:
    """Selection versus goal.

    Attributes:
        selected: Photos currently kept.
        target: Photos the goal asks for.
        status: Short, fit or over.
        estimated_pages: Pages the layout would produce for the current keepers.
    """

    selected: int
    target: int
    status: FitStatus
    estimated_pages: int

    @property
    def difference(self) -> int:
        """Positive when too many photos are kept, negative when too few."""
        return self.selected - self.target


def assess(selected: int, goal: AlbumGoal, estimated_pages: int) -> AlbumFit:
    """Compare a keeper count with the goal.

    A selection within one page's worth of photos of the target counts as a
    fit, because the layout never fills every page exactly.
    """
    slack = goal.photos_per_page
    diff = selected - goal.target_photos
    if diff < -slack:
        status = FitStatus.SHORT
    elif diff > slack:
        status = FitStatus.OVER
    else:
        status = FitStatus.FIT
    return AlbumFit(selected, goal.target_photos, status, estimated_pages)


def spread_quota(counts: dict[date, int], target: int, caps: dict[date, int]) -> dict[date, int]:
    """Share ``target`` photos between days in proportion to how many each day has now.

    Every day keeps at least one photo while there is room, no day gets more
    than ``caps`` (the photos it could offer), and the total is as close to
    ``target`` as the caps allow.

    Args:
        counts: Photos kept per day today.
        target: Photos the album needs in total.
        caps: Most photos each day can contribute.

    Returns:
        ``day -> how many to keep``.
    """
    days = sorted(counts)
    quota = {day: 0 for day in days}
    if not days or target <= 0:
        return quota
    weights = {day: max(counts[day], 1) for day in days}
    total_weight = sum(weights.values())
    for day in days:
        quota[day] = min(caps.get(day, 0), int(target * weights[day] / total_weight))
    # Hand out what is left, one photo at a time, to the days with the largest remainder.
    remainder = sorted(
        days, key=lambda d: target * weights[d] / total_weight - quota[d], reverse=True
    )
    left = target - sum(quota.values())
    while left > 0:
        progressed = False
        for day in remainder:
            if left > 0 and quota[day] < caps.get(day, 0):
                quota[day] += 1
                left -= 1
                progressed = True
        if not progressed:
            break
    return quota


def suggest_additions(photos: Iterable[PhotoItem], count: int) -> list[PhotoItem]:
    """The best photos to bring back when the album needs more.

    Photos rejected by hand and duplicates of a kept photo are never offered;
    the rest are ranked by overall score.
    """
    pool = [
        p
        for p in photos
        if not p.is_selected
        and not p.selection_locked
        and p.rejection_category is not RejectionCategory.DUPLICATE
    ]
    pool.sort(key=lambda p: (-p.metrics.overall_score, p.captured_at, p.rel_path))
    return pool[: max(count, 0)]


def suggest_removals(selected: Sequence[PhotoItem], count: int) -> list[PhotoItem]:
    """The weakest keepers to drop when the album has too many.

    Photos the user pinned (kept by hand) are never suggested. Crowded events lose
    photos first (each extra photo in an event lowers its photos' standing a
    little), so a cut thins every event instead of wiping one out.
    """
    free = [p for p in selected if p.is_selected and not p.selection_locked]
    totals: dict[str | None, int] = {}
    for photo in selected:
        if photo.is_selected:
            totals[photo.cluster_id] = totals.get(photo.cluster_id, 0) + 1
    ordered = sorted(free, key=lambda p: (p.metrics.overall_score, p.rel_path))
    removed: list[PhotoItem] = []
    for _ in range(min(max(count, 0), len(ordered))):
        pick = min(
            ordered,
            key=lambda p: p.metrics.overall_score - _CROWDING_WEIGHT * (totals[p.cluster_id] - 1),
        )
        ordered.remove(pick)
        totals[pick.cluster_id] -= 1
        removed.append(pick)
    return removed
