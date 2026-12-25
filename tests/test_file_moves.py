"""Moves that are repeated, cut short or blocked for a moment."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import pytest

from photoseder.domain.enums import FileActionMode, OrganizationStrategy
from photoseder.orchestrator.pipeline import Pipeline
from photoseder.services import safe_files
from photoseder.services.organizer import FolderOrganizer

DAY, MOVE, COPY = OrganizationStrategy.BY_DAY, FileActionMode.MOVE, FileActionMode.COPY


@pytest.fixture
def pipe(tmp_path: Path, make_photo) -> Pipeline:
    for index in range(6):
        make_photo(f"p{index}.jpg", seed=index, taken=datetime(2026, 8, 1 + index % 3, 9, index))
    pipeline = Pipeline(tmp_path)
    pipeline.scan_and_analyze()
    return pipeline


def _files(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*.jpg") if ".photo" not in str(p)}


def _cut_after(pipe: Pipeline, count: int) -> None:
    done: list[int] = []
    pipe.execute_organization(
        DAY, MOVE, progress=lambda n, total, name: done.append(n), stop=lambda: len(done) == count
    )


@pytest.mark.parametrize("mode", list(FileActionMode))
def test_doing_it_twice_changes_nothing(pipe: Pipeline, mode: FileActionMode) -> None:
    pipe.execute_organization(DAY, mode)
    after_once = _files(pipe.root)

    assert pipe.preview_organization(DAY, mode) == []
    pipe.execute_organization(DAY, mode)

    assert _files(pipe.root) == after_once


def test_a_day_folder_is_not_split_into_itself(pipe: Pipeline) -> None:
    pipe.execute_organization(DAY, MOVE)
    day = Pipeline(pipe.root / "2026-08-01")
    day.scan_and_analyze()

    assert day.preview_organization(DAY, MOVE) == []


def test_the_rest_can_be_finished_after_reopening(pipe: Pipeline) -> None:
    _cut_after(pipe, 2)
    assert pipe.unfinished_files()[1] == 4

    reopened = Pipeline(pipe.root)
    reopened.scan_and_analyze()
    assert reopened.unfinished_files()[1] == 4
    batch = reopened.resume_files()

    assert batch.executed_count == 6 and reopened.unfinished_files() is None
    assert all(p.absolute_path(pipe.root).is_file() for p in reopened.state.photos.values())
    assert all("/" in name for name in _files(pipe.root))


def test_a_move_that_was_cut_short_can_be_taken_back(pipe: Pipeline) -> None:
    before = _files(pipe.root)
    _cut_after(pipe, 4)

    pipe.undo_last_organization()

    assert _files(pipe.root) == before
    assert not [p for p in pipe.root.iterdir() if p.is_dir() and not p.name.startswith(".")]
    assert pipe.unfinished_files() is None


def test_a_move_that_was_cut_short_can_be_left(pipe: Pipeline) -> None:
    _cut_after(pipe, 2)
    now = _files(pipe.root)

    pipe.settle_files()

    assert pipe.unfinished_files() is None and _files(pipe.root) == now
    assert pipe.can_undo_organization()


def test_an_undo_that_was_cut_short_can_be_repeated(pipe: Pipeline) -> None:
    before = _files(pipe.root)
    pipe.execute_organization(DAY, MOVE)
    first = FolderOrganizer(pipe.root).last_batch().transactions[0]
    os.rename(first.destination, first.source)

    batch = pipe.undo_last_organization()

    assert batch.executed_count == 0 and _files(pipe.root) == before


def test_a_file_in_use_for_a_moment_is_moved_after_all(tmp_path: Path, monkeypatch) -> None:
    source, target = tmp_path / "a.jpg", tmp_path / "b.jpg"
    source.write_bytes(b"photo")
    real, tries = os.rename, []

    def busy(old, new) -> None:
        tries.append(1)
        if len(tries) < 3:
            raise PermissionError("in use")
        real(old, new)

    monkeypatch.setattr(safe_files.os, "rename", busy)
    safe_files.move_file(source, target)

    assert target.read_bytes() == b"photo" and not source.exists()


def test_a_file_that_stays_in_use_is_left_without_a_second_copy(
    tmp_path: Path, monkeypatch
) -> None:
    source, target = tmp_path / "a.jpg", tmp_path / "b.jpg"
    source.write_bytes(b"photo")

    def busy(old, new) -> None:
        raise PermissionError("in use")

    monkeypatch.setattr(safe_files.os, "rename", busy)
    monkeypatch.setattr(safe_files, "_WAITS", (0.0,))

    with pytest.raises(PermissionError):
        safe_files.move_file(source, target)
    assert source.read_bytes() == b"photo" and list(tmp_path.iterdir()) == [source]
