"""Portable album export and print-quality indicator."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from photoseder.domain.enums import LayoutTemplate, PrintLevel
from photoseder.domain.models import PhotoItem
from photoseder.orchestrator.pipeline import Pipeline
from photoseder.services.exporter import (
    cell_sizes_mm,
    effective_dpi,
    millimetres_per_pixel,
    print_level,
)
from photoseder.services.interfaces import ExportOptions


def _built(pipeline: Pipeline) -> Pipeline:
    """Curate the sample library and build its album."""
    pipeline.curate()
    pipeline.generate_album()
    return pipeline


def _photo(width: int, height: int) -> PhotoItem:
    """A minimal photo with the given pixel size."""
    return PhotoItem.from_dict(
        {
            "photo_id": "p",
            "rel_path": "p.jpg",
            "width": width,
            "height": height,
            "metrics": {},
            "size_bytes": 1,
            "mtime_ns": 1,
            "captured_at": "2026-01-01T00:00:00",
            "orientation": "horizontal",
        }
    )


def test_cell_sizes_cover_the_page_and_scale_with_template() -> None:
    # Arrange / Act
    hero = cell_sizes_mm(LayoutTemplate.HERO_SINGLE, 297, 210, False)
    quad = cell_sizes_mm(LayoutTemplate.QUAD_GRID, 297, 210, False)
    with_chapter = cell_sizes_mm(LayoutTemplate.HERO_SINGLE, 297, 210, True)

    # Assert
    assert len(hero) == 1 and len(quad) == 4
    assert quad[0][0] < hero[0][0] and quad[0][1] < hero[0][1]
    assert with_chapter[0][1] < hero[0][1]


def test_effective_dpi_math_and_levels() -> None:
    # Arrange: 3000 px across 254 mm (10 in) -> 300 dpi exactly.
    photo = _photo(3000, 2000)
    cell = (254.0, 169.3)

    # Act
    dpi = effective_dpi(photo, cell, crop=True)

    # Assert
    assert dpi == 300
    assert print_level(300) is PrintLevel.EXCELLENT
    assert print_level(299) is PrintLevel.GOOD
    assert print_level(150) is PrintLevel.GOOD
    assert print_level(149) is PrintLevel.LOW
    assert millimetres_per_pixel(photo, cell, crop=False) <= millimetres_per_pixel(
        photo, cell, crop=True
    )


def test_print_quality_report_lists_every_placed_photo(pipeline: Pipeline) -> None:
    # Arrange
    _built(pipeline)
    placed = sum(len(p.photo_ids) for p in pipeline.state.pages)

    # Act
    report = pipeline.print_quality_report(ExportOptions())

    # Assert
    assert len(report) == placed
    assert all(item.dpi > 0 and item.page >= 1 for item in report)
    # 1600 px photos on a big A4 cell are below 300 dpi.
    assert any(item.level is not PrintLevel.EXCELLENT for item in report)


def test_portable_folder_has_html_and_linked_images(pipeline: Pipeline) -> None:
    # Arrange
    _built(pipeline)

    # Act
    html_path = pipeline.export_portable(ExportOptions(title="Portable"))

    # Assert
    html = html_path.read_text(encoding="utf-8")
    images = sorted((html_path.parent / "images").glob("*.jpg"))
    assert html_path.name == "album.html" and images
    assert "data:image" not in html and "https://" not in html
    assert all(f"images/{image.name}" in html for image in images)


def test_portable_images_are_never_enlarged_and_respect_dpi(pipeline: Pipeline) -> None:
    # Arrange
    _built(pipeline)

    # Act
    high = pipeline.export_portable(ExportOptions(print_dpi=300), pipeline.root.parent / "hi")
    low = pipeline.export_portable(ExportOptions(print_dpi=100), pipeline.root.parent / "lo")

    # Assert
    def widest(folder: Path) -> int:
        return max(Image.open(f).width for f in (folder.parent / "images").glob("*.jpg"))

    assert widest(high) <= 1600  # source is 1600 px: never upscaled
    assert widest(low) <= widest(high)
    assert widest(low) < 1600


def test_captions_and_badges_appear_only_when_asked(pipeline: Pipeline) -> None:
    # Arrange
    _built(pipeline)

    # Act
    plain = pipeline.export_album(ExportOptions()).read_text(encoding="utf-8")
    rich = pipeline.export_album(ExportOptions(captions=True, quality_badges=True)).read_text(
        encoding="utf-8"
    )

    # Assert
    assert 'class="caption"' not in plain and 'class="badge' not in plain
    assert 'class="caption"' in rich and 'class="badge' in rich


def test_portable_export_needs_pages(pipeline: Pipeline) -> None:
    # Arrange: scanned but no album built.
    import pytest

    # Act / Assert
    with pytest.raises(ValueError):
        pipeline.export_portable(ExportOptions())


def test_spreads_group_pages_in_pairs_with_lone_ends() -> None:
    # Arrange
    from photoseder.services.exporter import HtmlAlbumExporter
    from photoseder.services.interfaces import ExportOptions

    pages = [{"n": i} for i in range(1, 8)]
    options = ExportOptions(spreads=True, lone_first=True, lone_last=True)

    # Act
    grouped = HtmlAlbumExporter._group_pages(pages, options)

    # Assert
    assert [[p["n"] for p in g] for g in grouped] == [[1], [2, 3], [4, 5], [6], [7]]
    flat = HtmlAlbumExporter._group_pages(pages, ExportOptions())
    assert len(flat) == 7 and all(len(g) == 1 for g in flat)
