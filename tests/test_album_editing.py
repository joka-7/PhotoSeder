"""Album editing and printing: crop focus, captions, cover photo, sizes, bleed, PDF."""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

import pytest
from PIL import Image

from photoseder.domain.enums import PageSize
from photoseder.orchestrator.pipeline import Pipeline
from photoseder.services import browser
from photoseder.services.interfaces import ExportOptions
from photoseder.services.thumbnails import ThumbnailCache


@pytest.fixture
def album(pipeline: Pipeline) -> Pipeline:
    pipeline.generate_album()
    return pipeline


def test_dragging_sets_the_order(album: Pipeline) -> None:
    page = max(album.state.pages, key=lambda p: len(p.photo_ids))
    order = list(reversed(page.photo_ids))

    album.reorder_page(page.page_id, order)

    assert album.state.pages[album.page_index(page.page_id)].photo_ids == order
    with pytest.raises(ValueError):
        album.reorder_page(page.page_id, order[:-1])


def test_focus_and_caption_survive_a_full_rescan(album: Pipeline) -> None:
    # Arrange
    photo = album.keepers()[0]
    album.set_focal_point(photo.photo_id, 12.5, 130)
    album.set_caption(photo.photo_id, "  סבתא\nרחל ")

    # Act
    album.scan_and_analyze(from_scratch=True)

    # Assert
    again = album.state.photos[photo.photo_id]
    assert (again.focal_x, again.focal_y, again.caption) == (12.5, 100.0, "סבתא רחל")
    album.reset_focal_point(photo.photo_id)
    assert (again.focal_x, again.focal_y) == (50.0, 50.0)


def test_caption_is_escaped_and_cover_photo_is_shown(album: Pipeline) -> None:
    photo = album.keepers()[0]
    album.set_caption(photo.photo_id, "<script>x</script>")
    album.set_cover_photo(photo.photo_id)

    page = album.export_album(ExportOptions()).read_text(encoding="utf-8")

    assert "&lt;script&gt;x" in page and "<script" not in page
    assert '<img class="photo"' in page


@pytest.mark.parametrize("size", list(PageSize))
def test_bleed_grows_the_sheet_on_every_side(album: Pipeline, size: PageSize) -> None:
    plain = album.export_album(ExportOptions(page_size=size)).read_text(encoding="utf-8")
    bleed = album.export_album(ExportOptions(page_size=size, bleed_mm=3)).read_text(
        encoding="utf-8"
    )
    width, height = size.dimensions_mm
    assert f"size: {width}mm {height}mm" in plain
    assert f"size: {width + 6}mm {height + 6}mm" in bleed


def _page_boxes(pdf: bytes) -> list[tuple[float, float]]:
    boxes = re.findall(rb"/MediaBox\s*\[\s*0 0 ([\d.]+) ([\d.]+)", pdf)
    return [(float(w) * 25.4 / 72, float(h) * 25.4 / 72) for w, h in boxes]


@pytest.mark.skipif(browser.find_browser() is None, reason="needs Edge or Chrome")
def test_pdf_has_one_sheet_per_page_in_the_right_size(album: Pipeline) -> None:
    # Arrange: a PDF of the user's own that must survive.
    target = album.root / "album.pdf"
    target.write_bytes(b"%PDF mine")

    # Act
    made = album.export_pdf(ExportOptions(page_size=PageSize.SQUARE_20, bleed_mm=3), target)
    again = album.export_pdf(ExportOptions(page_size=PageSize.SQUARE_20, bleed_mm=3), target)

    # Assert
    assert target.read_bytes() == b"%PDF mine" and made == again == album.root / "album_1.pdf"
    boxes = _page_boxes(made.read_bytes())
    assert len(boxes) == len(album.state.pages) + 1  # the cover
    assert all(abs(w - 206) < 1 and abs(h - 206) < 1 for w, h in boxes)


def test_pdf_without_a_browser_says_so(album: Pipeline, monkeypatch) -> None:
    monkeypatch.setattr(browser, "find_browsers", list)
    with pytest.raises(browser.BrowserNotFoundError):
        album.export_pdf()


@pytest.mark.skipif(not hasattr(os, "geteuid"), reason="needs shell scripts")
def test_pdf_tries_the_next_browser_and_says_why_it_failed(
    album: Pipeline, monkeypatch, tmp_path: Path
) -> None:
    # Arrange: one browser that breaks, one that works.
    broken, working = tmp_path / "broken", tmp_path / "working"
    broken.write_text("#!/bin/sh\necho no display >&2\nexit 7\n")
    working.write_text(
        '#!/bin/sh\nfor a in "$@"; do case $a in --print-to-pdf=*) '
        'printf %%PDF-1.4 > "${a#*=}";; esac; done\n'
    )
    broken.chmod(0o755)
    working.chmod(0o755)

    # Act / Assert
    monkeypatch.setattr(browser, "find_browsers", lambda: [str(broken), str(working)])
    assert album.export_pdf().read_bytes().startswith(b"%PDF")
    monkeypatch.setattr(browser, "find_browsers", lambda: [str(broken)])
    with pytest.raises(OSError, match="exit code 7 no display"):
        album.export_pdf()


def test_heic_photos_are_read_upright(tmp_path: Path) -> None:
    # Arrange: 400x200, red and blue halves, stored turned a quarter like phones do.
    library = tmp_path / "lib"
    library.mkdir()
    shutil.copy(Path(__file__).parent / "data" / "rotated.heic", library / "a.heic")

    # Act
    pipe = Pipeline(library)
    report = pipe.scan_and_analyze()

    # Assert
    assert not report.errors
    photo = next(iter(pipe.state.photos.values()))
    assert (photo.width, photo.height) == (200, 400)
    thumb = ThumbnailCache(library).path_for(photo)
    assert thumb is not None and Image.open(thumb).size == (200, 400)
    pipe.set_selected(photo.photo_id, True)
    pipe.generate_album()
    linked = pipe.export_album(ExportOptions(embed_images=False)).read_text(encoding="utf-8")
    assert "a.heic" not in re.findall(r'src="([^"]*)"', linked)  # browsers cannot show it
