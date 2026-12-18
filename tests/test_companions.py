"""Videos, RAW files and sidecars follow their photos and can be undone."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from photoseder.domain.enums import FileActionMode, OrganizationStrategy
from photoseder.domain.models import OrganizeOptions
from photoseder.orchestrator.pipeline import Pipeline

WITH = OrganizeOptions(include_companions=True)


def touch(path: Path, taken: datetime | None = None, data: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if taken:
        stamp = taken.timestamp()
        os.utime(path, (stamp, stamp))
    return path


def snapshot(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.name[0] != "."}


def make_library(root: Path) -> None:
    morning = datetime(2026, 10, 15, 9, 0, 0)
    touch(root / "a_sharp.dng", morning, b"raw")
    touch(root / "a_sharp.xmp", morning, b"<xmp/>")
    touch(root / "IMG_clip.MOV", morning.replace(minute=2), b"video")  # by timestamp
    touch(root / "far.mp4", datetime(2026, 10, 15, 3, 0, 0), b"video")  # too far away


def test_companions_are_ignored_unless_asked_for(library: Path) -> None:
    # Arrange
    make_library(library)
    pipe = Pipeline(library)
    pipe.scan_and_analyze()
    # Act
    batch = pipe.execute_organization(OrganizationStrategy.BY_EVENT, FileActionMode.MOVE)
    # Assert
    assert all(t.photo_id for t in batch.transactions)
    assert (library / "a_sharp.dng").exists()


def test_same_stem_files_follow_their_photo_and_are_journaled(library: Path) -> None:
    # Arrange
    make_library(library)
    pipe = Pipeline(library)
    pipe.scan_and_analyze()
    before = snapshot(library)
    # Act
    batch = pipe.execute_organization(OrganizationStrategy.BY_EVENT, FileActionMode.MOVE, WITH)
    # Assert
    photo = next(p for p in pipe.state.photos.values() if p.name == "a_sharp.jpg")
    folder = Path(photo.rel_path).parent
    assert (library / folder / "a_sharp.dng").read_bytes() == b"raw"
    assert (library / folder / "a_sharp.xmp").exists()
    assert not (library / "a_sharp.dng").exists()
    companions = [t for t in batch.transactions if not t.photo_id]
    assert {Path(t.destination).name for t in companions} >= {"a_sharp.dng", "a_sharp.xmp"}
    assert all(t.executed for t in companions)

    # Undo brings every file back, companions included
    pipe.undo_last_organization()
    assert snapshot(library) == before


def test_a_video_is_filed_by_timestamp_with_the_nearest_keeper(library: Path) -> None:
    # Arrange
    make_library(library)
    pipe = Pipeline(library)
    pipe.scan_and_analyze()
    # Act
    pipe.execute_organization(OrganizationStrategy.BY_EVENT, FileActionMode.MOVE, WITH)
    # Assert
    photo = next(p for p in pipe.state.photos.values() if p.name == "a_sharp.jpg")
    folder = Path(photo.rel_path).parent
    assert (library / folder / "IMG_clip.MOV").exists()  # two minutes from the morning photos
    assert (library / "far.mp4").exists()  # too far from any keeper: left alone


def test_by_day_files_every_video_under_its_date(library: Path) -> None:
    # Arrange
    make_library(library)
    pipe = Pipeline(library)
    pipe.scan_and_analyze()
    # Act
    pipe.execute_organization(OrganizationStrategy.BY_DAY, FileActionMode.MOVE, WITH)
    # Assert
    assert (library / "2026-10-15" / "far.mp4").exists()
    assert (library / "2026-10-15" / "IMG_clip.MOV").exists()


def test_renaming_by_date_renames_companions_with_their_photo(library: Path) -> None:
    # Arrange
    make_library(library)
    pipe = Pipeline(library)
    pipe.scan_and_analyze()
    # Act
    pipe.execute_organization(
        OrganizationStrategy.RENAME_BY_DATE,
        FileActionMode.MOVE,
        OrganizeOptions(rename_by_date=True, include_companions=True),
    )
    # Assert
    photo = next(p for p in pipe.state.photos.values() if p.name.startswith("2026-10-15_09-00-00"))
    stem = Path(photo.name).stem
    folder = library / Path(photo.rel_path).parent
    assert (folder / f"{stem}.dng").exists() and (folder / f"{stem}.xmp").exists()


def test_rejected_photo_takes_its_raw_file_to_the_rejected_folder(library: Path) -> None:
    # Arrange
    touch(library / "b_blurry.dng", datetime(2026, 10, 15, 9, 5, 0), b"raw-b")
    pipe = Pipeline(library)
    pipe.scan_and_analyze()
    # Act
    pipe.execute_organization(OrganizationStrategy.CULL_REJECTED, FileActionMode.MOVE, WITH)
    # Assert
    assert (library / "_Rejected_Quality" / "b_blurry.dng").read_bytes() == b"raw-b"


def test_copy_mode_copies_companions_and_undo_removes_the_copies(library: Path) -> None:
    # Arrange
    make_library(library)
    pipe = Pipeline(library)
    pipe.scan_and_analyze()
    before = snapshot(library)
    # Act
    pipe.execute_organization(OrganizationStrategy.BY_EVENT, FileActionMode.COPY, WITH)
    assert (library / "a_sharp.dng").exists()  # original still there
    pipe.undo_last_organization()
    # Assert
    assert snapshot(library) == before


def test_dry_run_lists_companions_but_touches_nothing(library: Path) -> None:
    # Arrange
    make_library(library)
    pipe = Pipeline(library)
    pipe.scan_and_analyze()
    before = snapshot(library)
    # Act
    plan = pipe.preview_organization(OrganizationStrategy.BY_EVENT, FileActionMode.MOVE, WITH)
    # Assert
    assert any(t.note.startswith("Companion") for t in plan)
    assert snapshot(library) == before
