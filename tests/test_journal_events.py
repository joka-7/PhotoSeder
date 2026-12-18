"""Relative-path undo journal and pure time-gap event clustering."""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta
from pathlib import Path

from photoseder.domain.enums import FileActionMode, OrganizationStrategy, Orientation
from photoseder.domain.models import AnalysisConfig, PhotoItem, QualityMetrics
from photoseder.orchestrator.pipeline import Pipeline
from photoseder.services.deduplicator import BurstDeduplicator


def snapshot(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.name[0] != "."}


# ----------------------------------------------------------------- journal


def test_journal_stores_paths_relative_to_the_project(pipeline: Pipeline) -> None:
    # Arrange / Act
    pipeline.execute_organization(OrganizationStrategy.CULL_REJECTED, FileActionMode.MOVE)
    raw = json.loads((pipeline.root / ".photoseder_journal.json").read_text(encoding="utf-8"))
    # Assert
    assert raw["version"] == 2
    batch = raw["batches"][0]
    for transaction in batch["transactions"]:
        assert not Path(transaction["source"]).is_absolute()
        assert not Path(transaction["destination"]).is_absolute()
    assert all(not Path(d).is_absolute() for d in batch["created_dirs"])
    assert str(pipeline.root) not in json.dumps(raw)


def test_undo_still_works_after_the_folder_was_moved(pipeline: Pipeline, tmp_path: Path) -> None:
    # Arrange
    original = pipeline.root
    before = snapshot(original)
    pipeline.execute_organization(OrganizationStrategy.BY_EVENT, FileActionMode.MOVE)
    moved_root = tmp_path.parent / (tmp_path.name + "_renamed")
    shutil.move(str(original), str(moved_root))

    # Act: reopen the project from its new location and undo
    reopened = Pipeline(moved_root)
    reopened.scan_and_analyze()
    undone = reopened.undo_last_organization()

    # Assert
    assert undone is not None
    assert snapshot(moved_root) == before
    assert not reopened.can_undo_organization()


def test_legacy_absolute_journal_can_still_be_read_and_undone(pipeline: Pipeline) -> None:
    # Arrange: rewrite the journal the way older versions wrote it (absolute paths)
    root = pipeline.root
    before = snapshot(root)
    pipeline.execute_organization(OrganizationStrategy.CULL_REJECTED, FileActionMode.MOVE)
    journal = root / ".photoseder_journal.json"
    raw = json.loads(journal.read_text(encoding="utf-8"))
    raw["version"] = 1
    for batch in raw["batches"]:
        for t in batch["transactions"]:
            t["source"] = str(root / t["source"])
            t["destination"] = str(root / t["destination"])
        batch["created_dirs"] = [str(root / d) for d in batch["created_dirs"]]
    journal.write_text(json.dumps(raw), encoding="utf-8")

    # Act
    fresh = Pipeline(root)
    undone = fresh.undo_last_organization()

    # Assert
    assert undone is not None and snapshot(root) == before


# ----------------------------------------------------------------- events


def photo(name: str, moment: datetime) -> PhotoItem:
    return PhotoItem(
        photo_id=name,
        rel_path=name,
        size_bytes=1,
        mtime_ns=1,
        captured_at=moment,
        width=100,
        height=100,
        orientation=Orientation.HORIZONTAL,
        metrics=QualityMetrics(),
    )


def test_late_night_party_stays_in_one_event() -> None:
    # Arrange: 22:00 -> 01:30 with small gaps, crossing midnight
    start = datetime(2026, 6, 5, 20, 0)
    photos = [photo(f"p{i}.jpg", start + timedelta(minutes=40 * i)) for i in range(8)]
    # Act
    clusters = BurstDeduplicator().cluster_events(photos, AnalysisConfig(event_gap_hours=3.0))
    # Assert
    assert len(clusters) == 1
    assert clusters[0].title == "2026-06-05_Evening"
    assert len(clusters[0].photo_ids) == 8


def test_a_long_gap_starts_a_new_event_named_by_its_start() -> None:
    # Arrange
    photos = [
        photo("a.jpg", datetime(2026, 6, 5, 9, 0)),
        photo("b.jpg", datetime(2026, 6, 5, 9, 30)),
        photo("c.jpg", datetime(2026, 6, 5, 14, 0)),  # 4.5 h later
        photo("d.jpg", datetime(2026, 6, 6, 2, 0)),  # night, 12 h later
    ]
    # Act
    clusters = BurstDeduplicator().cluster_events(photos, AnalysisConfig(event_gap_hours=3.5))
    # Assert
    assert [c.title for c in clusters] == [
        "2026-06-05_Morning",
        "2026-06-05_Afternoon",
        "2026-06-06_Night",
    ]


def test_clusters_with_the_same_start_name_get_a_suffix() -> None:
    # Arrange: two events that both start in the same morning part of the day
    photos = [
        photo("a.jpg", datetime(2026, 6, 5, 6, 0)),
        photo("b.jpg", datetime(2026, 6, 5, 10, 0)),  # 4 h gap, still "Morning"
    ]
    # Act
    clusters = BurstDeduplicator().cluster_events(photos, AnalysisConfig(event_gap_hours=3.0))
    # Assert
    assert [c.title for c in clusters] == ["2026-06-05_Morning", "2026-06-05_Morning_2"]
