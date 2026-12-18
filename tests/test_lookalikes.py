"""Global look-alike search: same answer as brute force, fast, and shape-aware."""

from __future__ import annotations

import time
from datetime import datetime, timedelta

import numpy as np

from photoseder.domain.enums import Orientation
from photoseder.domain.models import AnalysisConfig, PhotoItem, QualityMetrics
from photoseder.services.deduplicator import BurstDeduplicator, hamming_distance


def make(index: int, dhash: int, width: int = 1600, height: int = 1067) -> PhotoItem:
    return PhotoItem(
        photo_id=f"p{index}",
        rel_path=f"p{index}.jpg",
        size_bytes=1,
        mtime_ns=1,
        captured_at=datetime(2026, 1, 1) + timedelta(days=index),  # far apart in time
        width=width,
        height=height,
        orientation=Orientation.HORIZONTAL,
        metrics=QualityMetrics(),
        dhash=dhash,
    )


def flip_bits(value: int, bits: list[int]) -> int:
    for bit in bits:
        value ^= 1 << bit
    return value


CONFIG = AnalysisConfig(similar_anywhere=True, burst_hamming_distance=6)


def brute_force(photos: list[PhotoItem]) -> set[frozenset[str]]:
    """Single-linkage groups by the plain definition (O(n^2) in Python)."""
    parent = {p.photo_id: p.photo_id for p in photos}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, a in enumerate(photos):
        for b in photos[i + 1 :]:
            ratio = (a.width / a.height) / (b.width / b.height)
            if hamming_distance(a.dhash, b.dhash) <= 6 and 1 / 1.1 <= ratio <= 1.1:
                parent[find(a.photo_id)] = find(b.photo_id)
    groups: dict[str, set[str]] = {}
    for p in photos:
        groups.setdefault(find(p.photo_id), set()).add(p.photo_id)
    return {frozenset(g) for g in groups.values()}


def test_matches_a_brute_force_search() -> None:
    # Arrange: 300 random hashes plus planted near-duplicates (including a chain)
    rng = np.random.default_rng(7)
    hashes = [int(v) for v in rng.integers(0, 2**63, size=300, dtype=np.uint64)]
    hashes[10] = flip_bits(hashes[3], [1, 9, 20])
    hashes[11] = flip_bits(hashes[10], [30, 31, 40, 41, 50])  # chains to 3 through 10
    hashes[50] = hashes[49]
    photos = [make(i, h) for i, h in enumerate(hashes)]
    # Act
    groups = BurstDeduplicator().group_bursts(photos, CONFIG)
    # Assert
    assert {frozenset(p.photo_id for p in g) for g in groups} == brute_force(photos)
    assert any({"p3", "p10", "p11"} <= {p.photo_id for p in g} for g in groups)


def test_a_different_shape_is_not_a_duplicate() -> None:
    # Arrange: identical hashes, but one is a square crop of the other
    photos = [make(0, 12345), make(1, 12345, width=1000, height=1000), make(2, 12345)]
    # Act
    groups = BurstDeduplicator().group_bursts(photos, CONFIG)
    # Assert
    assert sorted(sorted(p.photo_id for p in g) for g in groups) == [["p0", "p2"], ["p1"]]


def test_ten_thousand_photos_take_seconds_not_minutes() -> None:
    # Arrange
    rng = np.random.default_rng(1)
    hashes = [int(v) for v in rng.integers(0, 2**63, size=10_000, dtype=np.uint64)]
    hashes[9_000] = flip_bits(hashes[5], [2, 3])
    photos = [make(i % 3000, h) for i, h in enumerate(hashes)]
    for i, photo in enumerate(photos):
        photo.photo_id = f"p{i}"
        photo.rel_path = f"p{i}.jpg"
    # Act
    started = time.perf_counter()
    groups = BurstDeduplicator().group_bursts(photos, CONFIG)
    elapsed = time.perf_counter() - started
    # Assert
    assert elapsed < 15
    pair = next(g for g in groups if len(g) > 1)
    assert {p.photo_id for p in pair} == {"p5", "p9000"}


def test_popcount_fallback_agrees_with_numpy_two(monkeypatch) -> None:  # noqa: ANN001
    # Arrange
    from photoseder.services import deduplicator

    values = np.random.default_rng(3).integers(0, 2**63, size=(40, 7), dtype=np.uint64)
    expected = deduplicator._popcount64(values)
    # Act: pretend to be NumPy 1.x, which has no bitwise_count
    monkeypatch.delattr(np, "bitwise_count")
    fallback = deduplicator._popcount64(values)
    # Assert
    assert (fallback == expected).all()
