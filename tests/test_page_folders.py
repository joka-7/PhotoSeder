"""Sorting photos into one folder per album page."""

from __future__ import annotations

from photoseder.domain.enums import FileActionMode, OrganizationStrategy
from photoseder.domain.models import OrganizeOptions
from photoseder.orchestrator.pipeline import PAGE_FOLDERS_DIR, Pipeline

BY_PAGE = OrganizationStrategy.BY_PAGE


def _album(pipeline: Pipeline) -> Pipeline:
    pipeline.generate_album(max_photos_per_page=2)
    return pipeline


def test_every_album_photo_goes_to_its_page_folder(pipeline: Pipeline) -> None:
    # Arrange
    _album(pipeline)
    expected = {
        photo_id: index
        for index, page in enumerate(pipeline.state.pages, start=1)
        for photo_id in page.photo_ids
    }

    # Act
    batch = pipeline.execute_organization(BY_PAGE, FileActionMode.MOVE)

    # Assert
    assert batch.executed_count == len(expected) > 0
    for photo_id, number in expected.items():
        photo = pipeline.state.photos[photo_id]
        assert photo.rel_path.startswith(f"{PAGE_FOLDERS_DIR}/Page_{number:02d}/")
        assert photo.absolute_path(pipeline.root).is_file()


def test_photos_outside_the_album_stay_put(pipeline: Pipeline) -> None:
    # Arrange
    _album(pipeline)
    placed = {pid for page in pipeline.state.pages for pid in page.photo_ids}
    outside = {pid: p.rel_path for pid, p in pipeline.state.photos.items() if pid not in placed}
    assert outside

    # Act
    pipeline.execute_organization(BY_PAGE, FileActionMode.MOVE)

    # Assert
    assert {pid: pipeline.state.photos[pid].rel_path for pid in outside} == outside


def test_numbering_prefix_follows_page_order_and_undo_restores(pipeline: Pipeline) -> None:
    # Arrange
    _album(pipeline)
    original = {pid: p.rel_path for pid, p in pipeline.state.photos.items()}
    first = pipeline.state.pages[0]

    # Act
    pipeline.execute_organization(
        BY_PAGE, FileActionMode.MOVE, OrganizeOptions(number_in_page=True)
    )
    names = [pipeline.state.photos[pid].rel_path.rsplit("/", 1)[1] for pid in first.photo_ids]
    pipeline.undo_last_organization()

    # Assert
    assert [n[:3] for n in names] == [f"{i:02d}_" for i in range(1, len(names) + 1)]
    assert all((pipeline.root / rel).is_file() for rel in original.values())


def test_without_pages_nothing_is_planned(pipeline: Pipeline) -> None:
    # Arrange / Act
    plan = pipeline.preview_organization(BY_PAGE, FileActionMode.MOVE)

    # Assert
    assert plan == []
