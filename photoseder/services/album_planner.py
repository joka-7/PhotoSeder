"""Pure helpers that turn "how big should the album be" into photo counts.

The user decides how many pages the book has and how many photos sit on a
page; everything here is arithmetic and ranking over already scored photos, so
it needs no disk access and is trivial to test.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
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
        photos_per_page: Typical number of photos on a page (1-12).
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


def spread_quota(counts: dict[str, int], target: int, caps: dict[str, int]) -> dict[str, int]:
    """Share ``target`` photos between days or events in proportion to how many each day has now.

    Every day keeps at least one photo while there is room, no day gets more
    than ``caps`` (the photos it could offer), and the total is as close to
    ``target`` as the caps allow.

    Args:
        counts: Photos kept per day (or event) today.
        target: Photos the album needs in total.
        caps: Most photos each day can contribute.

    Returns:
        ``key -> how many to keep``.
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


def share_pages(counts: dict[str, int], pages: int, most_per_page: int) -> dict[str, int]:
    """Share the album's pages between events in proportion to their photos.

    Every event gets enough pages for its photos and never more pages than
    photos. The total is ``pages`` whenever those two limits allow it.

    Args:
        counts: Photos per event, in album order.
        pages: Pages the album should have.
        most_per_page: Most photos one page can hold.
    """
    shares = {key: -(-count // most_per_page) for key, count in counts.items()}
    room = {key for key, count in counts.items() if shares[key] < count}
    for _ in range(pages - sum(shares.values())):
        if not room:
            break
        fullest = max(room, key=lambda key: counts[key] / shares[key])
        shares[fullest] += 1
        if shares[fullest] >= counts[fullest]:
            room.discard(fullest)
    return shares


def suggest_additions(photos: Iterable[PhotoItem], count: int) -> list[PhotoItem]:
    """The best photos to bring back when the album needs more.

    Photos rejected by hand and duplicates of a kept photo are never offered;
    the rest are ranked by overall score.
    """
    pool = [
        p
        for p in photos
        if not p.is_selected
        and not p.is_pinned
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
    free = [p for p in selected if p.is_selected and not p.is_pinned]
    totals: dict[str | None, int] = {}
    for photo in selected:
        if photo.is_selected:
            totals[photo.cluster_id] = totals.get(photo.cluster_id, 0) + 1
    # Inside one event the weakest photo always goes first, so only the first
    # one of each event has to be compared.
    queues: dict[str | None, deque[PhotoItem]] = {}
    for photo in sorted(free, key=lambda p: (p.metrics.overall_score, p.rel_path)):
        queues.setdefault(photo.cluster_id, deque()).append(photo)
    removed: list[PhotoItem] = []
    for _ in range(min(max(count, 0), len(free))):
        event = min(
            (key for key, queue in queues.items() if queue),
            key=lambda k: (
                queues[k][0].metrics.overall_score - _CROWDING_WEIGHT * (totals[k] - 1),
                queues[k][0].metrics.overall_score,
                queues[k][0].rel_path,
            ),
        )
        removed.append(queues[event].popleft())
        totals[event] -= 1
    return removed
