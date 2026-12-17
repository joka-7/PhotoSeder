"""Perceptual hashing, burst deduplication and chronological event clustering.

Algorithms:
    **dHash (difference hash).** The grayscale image is shrunk to 9x8 pixels
    with area averaging, which discards detail and keeps the coarse luminance
    structure. For each of the 8 rows, every pixel is compared with its right
    neighbour: bit ``i`` is 1 when ``P[y, x + 1] > P[y, x]``. The 8 x 8 = 64
    comparisons form a 64-bit integer that encodes the *horizontal gradient
    direction* of the image. Small changes in exposure, compression or framing
    flip only a few bits, so near-identical frames have a small Hamming
    distance ``popcount(a XOR b)``.

    **Burst culling.** Photos are sorted by capture time and chained: a photo
    joins the current burst when it was taken within ``burst_window_seconds``
    of the previous photo *and* their hashes differ by at most
    ``burst_hamming_distance`` bits. Chaining against the previous member
    (rather than the first) follows slow drifts across a long burst. The
    keeper of each burst maximizes ``(passes quality, overall_score,
    eyes_open)``; the rest are rejected as duplicates.

    **Event clustering.** Walking the same chronological order, a new cluster
    starts only when the gap to the previous photo is at least
    ``event_gap_hours`` (default 3 h); midnight is *not* a boundary, so a late
    evening that runs past 00:00 stays one chapter. Clusters are titled
    ``YYYY-MM-DD_<Morning|Afternoon|Evening|Night>`` from their start
    timestamp, with ``_2``, ``_3`` when two clusters would share a title.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta

import cv2
import numpy as np

from photoseder.domain.enums import RejectionCategory
from photoseder.domain.models import AnalysisConfig, EventCluster, PhotoItem

BURST_REJECTION_REASON = "Burst duplicate (kept sharper/better version)"

_POPCOUNT = np.array([bin(i).count("1") for i in range(256)], dtype=np.uint8)

_HASH_WIDTH = 9
_HASH_HEIGHT = 8

#: Look-alikes must have the same shape: aspect ratios may differ by at most 10 %.
LOOKALIKE_ASPECT_TOLERANCE = 0.10
#: Rows compared against every hash at once (a block of 256 x 10,000 uint64 is 20 MB).
_SIMILARITY_BLOCK = 256


def _popcount64(values: np.ndarray) -> np.ndarray:
    """Number of set bits in each ``uint64`` of ``values`` (any shape)."""
    if hasattr(np, "bitwise_count"):  # NumPy 2
        return np.bitwise_count(values)
    as_bytes = np.ascontiguousarray(values).view(np.uint8).reshape(*values.shape, 8)
    return _POPCOUNT[as_bytes].sum(axis=-1)


def compute_dhash(gray: np.ndarray) -> int:
    """Compute the 64-bit horizontal difference hash of a grayscale image.

    Args:
        gray: Single-channel ``uint8`` image of any size.

    Returns:
        A 64-bit integer; bit order is row-major, most significant bit first.
    """
    small = cv2.resize(gray, (_HASH_WIDTH, _HASH_HEIGHT), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    value = 0
    for bit in bits:
        value = (value << 1) | int(bit)
    return value


def hamming_distance(hash_a: int, hash_b: int) -> int:
    """Number of differing bits between two hashes."""
    return (hash_a ^ hash_b).bit_count()


def day_part(moment: datetime) -> str:
    """Name the part of the day a timestamp falls in."""
    hour = moment.hour
    if 5 <= hour < 12:
        return "Morning"
    if 12 <= hour < 17:
        return "Afternoon"
    if 17 <= hour < 22:
        return "Evening"
    return "Night"


def _chronological(photos: Sequence[PhotoItem]) -> list[PhotoItem]:
    """Sort photos by capture time, breaking ties by path for determinism."""
    return sorted(photos, key=lambda p: (p.captured_at, p.rel_path))


class BurstDeduplicator:
    """dHash-based burst culling and time-gap event clustering."""

    def group_bursts(
        self, photos: Sequence[PhotoItem], config: AnalysisConfig
    ) -> list[list[PhotoItem]]:
        """Group consecutive near-identical photos.

        Args:
            photos: Photos in any order.
            config: Supplies the burst window and Hamming threshold.

        Returns:
            Chronological groups; a photo with no near-duplicate neighbour
            forms a group of one.
        """
        if config.similar_anywhere:
            return self._group_by_similarity(photos, config)
        window = timedelta(seconds=config.burst_window_seconds)
        groups: list[list[PhotoItem]] = []
        for photo in _chronological(photos):
            if groups:
                previous = groups[-1][-1]
                close_in_time = photo.captured_at - previous.captured_at <= window
                similar = (
                    hamming_distance(photo.dhash, previous.dhash) <= config.burst_hamming_distance
                )
                if close_in_time and similar:
                    groups[-1].append(photo)
                    continue
            groups.append([photo])
        return groups

    @staticmethod
    def _group_by_similarity(
        photos: Sequence[PhotoItem], config: AnalysisConfig
    ) -> list[list[PhotoItem]]:
        """Group look-alike photos regardless of when they were taken.

        Every pair whose hashes differ by at most ``burst_hamming_distance``
        bits *and* whose shapes agree (aspect ratios within
        :data:`LOOKALIKE_ASPECT_TOLERANCE`) is joined (single linkage), so a
        duplicate saved weeks later or copied into another folder is still
        found, while a crop to another shape or a rotated copy is not
        mistaken for one.

        The comparison is vectorized: the hash of a block of photos is XOR-ed
        with all hashes at once and the differing bits are counted by NumPy,
        so 10,000 photos take about a second. Only the (few) matching pairs
        reach the Python-level union-find.
        """
        ordered = _chronological(photos)
        count = len(ordered)
        if count == 0:
            return []
        hashes = np.array([p.dhash for p in ordered], dtype=np.uint64)
        shapes = np.log(
            np.array([max(p.width, 1) / max(p.height, 1) for p in ordered], dtype=np.float64)
        )
        tolerance = np.log1p(LOOKALIKE_ASPECT_TOLERANCE)
        threshold = config.burst_hamming_distance
        parent = list(range(count))

        def find(index: int) -> int:
            while parent[index] != index:
                parent[index] = parent[parent[index]]
                index = parent[index]
            return index

        columns = np.arange(count)
        for start in range(0, count - 1, _SIMILARITY_BLOCK):
            stop = min(start + _SIMILARITY_BLOCK, count)
            distances = _popcount64(np.bitwise_xor(hashes[start:stop, None], hashes[None, :]))
            close = distances <= threshold
            close &= np.abs(shapes[start:stop, None] - shapes[None, :]) <= tolerance
            close &= columns[None, :] > np.arange(start, stop)[:, None]  # each pair once
            rows, cols = np.nonzero(close)
            for row, col in zip((rows + start).tolist(), cols.tolist(), strict=True):
                a, b = find(row), find(col)
                if a != b:
                    parent[b] = a

        buckets: dict[int, list[PhotoItem]] = {}
        for index, photo in enumerate(ordered):
            buckets.setdefault(find(index), []).append(photo)
        return sorted(buckets.values(), key=lambda g: (g[0].captured_at, g[0].rel_path))

    def mark_bursts(self, photos: Sequence[PhotoItem], config: AnalysisConfig) -> int:
        """Keep the best photo of every burst and reject the others.

        The method is idempotent provided automatic quality decisions were
        refreshed first (see ``Analyzer.rescore``): it clears every previous
        ``burst_id`` and only rejects photos that are currently selected and
        not locked by the user.

        Args:
            photos: All photos of the project.
            config: Supplies the burst window and Hamming threshold.

        Returns:
            Number of photos rejected as burst duplicates.
        """
        for photo in photos:
            photo.burst_id = None

        rejected = 0
        for group in self.group_bursts(photos, config):
            if len(group) < 2:
                continue
            burst_id = f"burst_{group[0].photo_id}"
            keeper = max(
                group,
                key=lambda p: (
                    p.is_selected,
                    p.metrics.overall_score,
                    p.metrics.eyes_open,
                    # Earlier frame wins a perfect tie (deterministic).
                    -p.captured_at.timestamp(),
                ),
            )
            for photo in group:
                photo.burst_id = burst_id
                if photo is keeper or photo.selection_locked or not photo.is_selected:
                    continue
                photo.is_selected = False
                photo.rejection_category = RejectionCategory.DUPLICATE
                photo.rejection_reason = BURST_REJECTION_REASON
                rejected += 1
        return rejected

    def cluster_events(
        self, photos: Sequence[PhotoItem], config: AnalysisConfig
    ) -> list[EventCluster]:
        """Partition photos into chronological chapters.

        Every photo (keeper or not) is assigned a ``cluster_id`` so a photo
        restored later already belongs to a chapter.

        Args:
            photos: All photos of the project.
            config: Supplies ``event_gap_hours``.

        Returns:
            Clusters in chronological order.
        """
        gap = timedelta(hours=config.event_gap_hours)
        clusters: list[EventCluster] = []
        used_titles: dict[str, int] = {}
        previous: PhotoItem | None = None

        for photo in _chronological(photos):
            # Time gap only: a party that runs past midnight stays one event.
            starts_new = previous is None or photo.captured_at - previous.captured_at >= gap
            if starts_new:
                base = f"{photo.captured_at:%Y-%m-%d}_{day_part(photo.captured_at)}"
                used_titles[base] = used_titles.get(base, 0) + 1
                count = used_titles[base]
                title = base if count == 1 else f"{base}_{count}"
                clusters.append(
                    EventCluster(
                        cluster_id=title,
                        title=title,
                        start=photo.captured_at,
                        end=photo.captured_at,
                    )
                )
            cluster = clusters[-1]
            cluster.end = photo.captured_at
            cluster.photo_ids.append(photo.photo_id)
            photo.cluster_id = cluster.cluster_id
            previous = photo
        return clusters
