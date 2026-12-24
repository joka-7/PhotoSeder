"""Print-ready HTML5 / CSS Grid album renderer (Jinja2, no remote assets).

Design:
    Each :class:`AlbumPage` becomes one fixed-size ``<section class="page">``
    whose photo area is a CSS Grid chosen by the page's
    :class:`LayoutTemplate`:

    ============== =========================== ==========================
    Template       Grid (rows / columns)       Notes
    ============== =========================== ==========================
    hero_single    ``1fr / 1fr``               one full-bleed cell
    duo_vertical   ``1fr / 1fr 1fr``           side by side
    duo_horizontal ``1fr 1fr / 1fr``           stacked
    trio_feature   ``1fr 1fr / 2fr 1fr``       first cell spans both rows
    quad_grid      ``1fr 1fr / 1fr 1fr``       2 x 2
    five_feature   ``1fr 1fr / 2fr 1fr 1fr``   first cell spans both rows
    six_grid       ``1fr 1fr / 1fr 1fr 1fr``   3 x 2
    ============== =========================== ==========================

    All lengths derive from one CSS variable, ``--u`` ("one page
    millimetre"). In print ``--u`` is exactly ``1mm`` and ``@page`` sets the
    sheet to the album format with zero margins, so one section fills one
    sheet. On screen ``--u`` shrinks to fit the viewport, which makes the same
    document usable as a browser preview and as the embedded page preview in
    the Streamlit studio.

Privacy:
    The document references no fonts, scripts or stylesheets from the
    network. With ``embed_images`` every photo is inlined as a base64 JPEG,
    so the single file is fully self-contained; otherwise photos are linked
    by relative path.
"""

from __future__ import annotations

import math
import os
import re
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from jinja2 import Environment, select_autoescape

from photoseder.domain.enums import LayoutTemplate, PrintLevel
from photoseder.domain.models import PRINT_DPI_GOOD, PRINT_DPI_MIN, AlbumPage, PhotoItem
from photoseder.services.interfaces import ExportOptions, PrintQuality
from photoseder.services.labels import event_label, format_date
from photoseder.services.state_manager import EXPORT_MARKER, is_exported_album
from photoseder.services.thumbnails import encode_jpeg, jpeg_data_uri, load_upright_rgb

type ImageSource = Callable[[PhotoItem], str]
"""Maps a photo to the value of its ``<img src>`` attribute."""

_EMBED_JPEG_QUALITY = 90
_PRINT_JPEG_QUALITY = 92
_PAGE_PADDING_MM = 10.0
_GRID_GAP_MM = 4.0
#: Columns and rows of the even grids used for pages with many photos.
_GRID_SHAPES = {
    LayoutTemplate.GRID_8: (4, 2),
    LayoutTemplate.GRID_9: (3, 3),
    LayoutTemplate.GRID_10: (5, 2),
    LayoutTemplate.GRID_12: (4, 3),
}
_CHAPTER_HEIGHT_MM = 11.0
_MM_PER_INCH = 25.4
PORTABLE_HTML_NAME = "album.html"
PORTABLE_IMAGE_DIR = "images"
#: Written into every exported document, to tell our files from the user's own.
GENERATOR_TAG = '<meta name="generator" content="PhotoSeder">'
_EXPORTED_IMAGE = re.compile(r"\d{3,}_.+\.jpg")
#: Share of the page's width and height the cover photo takes.
_COVER_PHOTO_SHARE = (0.62, 0.52)
_CENTER = "50.0% 50.0%"
#: Formats a browser cannot show from a link; they are always embedded.
_NOT_FOR_BROWSERS = frozenset({".heic", ".heif", ".tif", ".tiff"})


def cell_sizes_mm(
    template: LayoutTemplate, page_w: float, page_h: float, has_chapter: bool
) -> list[tuple[float, float]]:
    """Physical ``(width, height)`` in millimetres of each cell of a page layout.

    Mirrors the CSS Grid of the template: page padding, the chapter heading
    and the gap between cells are taken into account.
    """
    width = page_w - 2 * _PAGE_PADDING_MM
    height = page_h - 2 * _PAGE_PADDING_MM - (_CHAPTER_HEIGHT_MM if has_chapter else 0.0)
    half_w, half_h = (width - _GRID_GAP_MM) / 2, (height - _GRID_GAP_MM) / 2
    match template:
        case LayoutTemplate.HERO_SINGLE:
            return [(width, height)]
        case LayoutTemplate.DUO_VERTICAL:
            return [(half_w, height)] * 2
        case LayoutTemplate.DUO_HORIZONTAL:
            return [(width, half_h)] * 2
        case LayoutTemplate.TRIO_FEATURE:
            wide, narrow = (width - _GRID_GAP_MM) * 2 / 3, (width - _GRID_GAP_MM) / 3
            return [(wide, height), (narrow, half_h), (narrow, half_h)]
        case LayoutTemplate.QUAD_GRID:
            return [(half_w, half_h)] * 4
        case LayoutTemplate.FIVE_FEATURE:
            unit = (width - 2 * _GRID_GAP_MM) / 4
            return [(unit * 2, height), *[(unit, half_h)] * 4]
        case LayoutTemplate.SIX_GRID:
            return [((width - 2 * _GRID_GAP_MM) / 3, half_h)] * 6
        case (
            LayoutTemplate.GRID_8
            | LayoutTemplate.GRID_9
            | LayoutTemplate.GRID_10
            | (LayoutTemplate.GRID_12)
        ):
            columns, rows = _GRID_SHAPES[template]
            cell_w = (width - (columns - 1) * _GRID_GAP_MM) / columns
            cell_h = (height - (rows - 1) * _GRID_GAP_MM) / rows
            return [(cell_w, cell_h)] * template.capacity
    return [(width, height)] * template.capacity


def millimetres_per_pixel(photo: PhotoItem, cell: tuple[float, float], crop: bool) -> float:
    """How many millimetres one source pixel covers once the photo fills its cell."""
    ratios = (cell[0] / max(photo.width, 1), cell[1] / max(photo.height, 1))
    return max(ratios) if crop else min(ratios)


def effective_dpi(photo: PhotoItem, cell: tuple[float, float], crop: bool) -> int:
    """Pixels per inch of the photo at the size of its cell on the printed page."""
    return round(_MM_PER_INCH / millimetres_per_pixel(photo, cell, crop))


def print_level(dpi: int) -> PrintLevel:
    """Classify a resolution: 300+ excellent, 150+ good, otherwise low."""
    if dpi >= PRINT_DPI_GOOD:
        return PrintLevel.EXCELLENT
    if dpi >= PRINT_DPI_MIN:
        return PrintLevel.GOOD
    return PrintLevel.LOW


def _safe_stem(name: str) -> str:
    """A file name stem that is safe in a URL and on every file system."""
    stem = re.sub(r"[^\w.-]+", "_", Path(name).stem, flags=re.UNICODE).strip("._")
    return stem[:60] or "photo"


_TEMPLATE = (
    """<!DOCTYPE html>
<html lang="{{ lang }}">
<head>
<meta charset="utf-8">
"""
    + GENERATOR_TAG
    + """
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ title }}</title>
<style>
  @page { size: {{ sheet_w }}mm {{ sheet_h }}mm; margin: 0; }
  :root {
    --u: min(1mm, calc({{ fit_w }}vw / {{ sheet_w }}), calc({{ fit_h }}vh / {{ sheet_h }}));
    --paper: #ffffff;
    --ink: #1f2328;
    --muted: #6b7280;
    --desk: {{ desk_color }};
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; background: var(--desk); color: var(--ink);
    font-family: "Segoe UI", "Helvetica Neue", Arial, "Noto Sans Hebrew", sans-serif;
    -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  .page { position: relative; display: flex; flex-direction: column; overflow: hidden;
    width: calc({{ sheet_w }} * var(--u)); height: calc({{ sheet_h }} * var(--u));
    padding: calc({{ padding }} * var(--u)); margin: calc({{ page_gap }} * var(--u)) auto;
    background: var(--paper);
    box-shadow: 0 calc(1 * var(--u)) calc(6 * var(--u)) rgba(0, 0, 0, .35);
    break-after: page; page-break-after: always; break-inside: avoid; }
  .chapter { margin: 0 0 calc(4 * var(--u)); text-align: center; font-weight: 600;
    font-size: calc(4.6 * var(--u)); letter-spacing: .06em; color: var(--muted); }
  .grid { flex: 1; min-height: 0; display: grid; gap: calc(4 * var(--u)); }
  .hero_single { grid-template: 1fr / 1fr; }
  .duo_vertical { grid-template: 1fr / 1fr 1fr; }
  .duo_horizontal { grid-template: 1fr 1fr / 1fr; }
  .trio_feature { grid-template: 1fr 1fr / 2fr 1fr; }
  .trio_feature .cell:first-child { grid-row: 1 / span 2; }
  .quad_grid { grid-template: 1fr 1fr / 1fr 1fr; }
  .five_feature { grid-template: 1fr 1fr / 2fr 1fr 1fr; }
  .five_feature .cell:first-child { grid-row: 1 / span 2; }
  .six_grid { grid-template: 1fr 1fr / 1fr 1fr 1fr; }
  .grid_8 { grid-template: repeat(2, 1fr) / repeat(4, 1fr); }
  .grid_9 { grid-template: repeat(3, 1fr) / repeat(3, 1fr); }
  .grid_10 { grid-template: repeat(2, 1fr) / repeat(5, 1fr); }
  .grid_12 { grid-template: repeat(3, 1fr) / repeat(4, 1fr); }
  .spread { display: flex; justify-content: center;
    direction: {{ 'rtl' if lang == 'he' else 'ltr' }}; }
  .spread .page { margin-left: 0; margin-right: 0; }
  .cell { position: relative; min-width: 0; min-height: 0; overflow: hidden; }
  .cell img { position: absolute; inset: 0; width: 100%; height: 100%; display: block;
    object-fit: {{ 'cover' if crop_to_fill else 'contain' }}; object-position: center 35%; }
  .caption { position: absolute; left: 0; right: 0; bottom: 0; padding: calc(1.2 * var(--u))
    calc(2.4 * var(--u)); font-size: calc(2.4 * var(--u)); color: #fff;
    background: linear-gradient(transparent, rgba(0, 0, 0, .55)); }
  .badge { position: absolute; top: calc(1.5 * var(--u)); left: calc(1.5 * var(--u));
    padding: calc(.6 * var(--u)) calc(1.8 * var(--u)); border-radius: calc(2 * var(--u));
    font-size: calc(2.2 * var(--u)); font-weight: 600; color: #fff; background: #2f855a; }
  .badge.good { background: #b7791f; }
  .badge.low { background: #c53030; }
  .cell.empty { border: calc(.4 * var(--u)) dashed #c9ced6; }
  .folio { position: absolute; left: 0; right: 0; bottom: calc({{ 3.2 + bleed }} * var(--u));
    text-align: center; font-size: calc(2.6 * var(--u)); color: var(--muted); }
  .cover { align-items: center; justify-content: center; text-align: center; }
  .cover h1 { margin: 0; font-size: calc(15 * var(--u)); font-weight: 300; letter-spacing: .02em; }
  .cover .rule { width: calc(40 * var(--u)); height: calc(.5 * var(--u));
    margin: calc(8 * var(--u)) auto; background: var(--ink); }
  .cover p { margin: 0; font-size: calc(4.4 * var(--u)); color: var(--muted); }
  .cover .photo { width: {{ (100 * cover_share[0]) | round(1) }}%;
    height: {{ (100 * cover_share[1]) | round(1) }}%; object-fit: cover;
    margin-bottom: calc(9 * var(--u)); }
  @media print {
    :root { --u: 1mm; }
    html, body { background: #fff; }
    .page { margin: 0; box-shadow: none; }
    .page:last-child { break-after: auto; page-break-after: auto; }
    .spread { display: block; }
    .badge { display: none; }
  }
</style>
</head>
<body>
{% if cover %}
<section class="page cover">
  {% if cover.src %}<img class="photo" src="{{ cover.src }}" alt=""
    style="object-position: {{ cover.position }};">{% endif %}
  <h1 dir="auto">{{ title }}</h1>
  <div class="rule"></div>
  <p dir="auto">{{ cover.subtitle }}</p>
</section>
{% endif %}
{% for group in groups %}
<div class="spread">
{% for page in group %}
<section class="page">
  {% if page.chapter_title %}<h2 class="chapter" dir="auto">{{ page.chapter_title }}</h2>{% endif %}
  <div class="grid {{ page.template }}">
    {% for cell in page.cells %}
    {% if cell.src %}<div class="cell"><img src="{{ cell.src }}" alt="{{ cell.alt }}"
      style="object-position: {{ cell.position }};">
      {% if cell.caption %}<div class="caption" dir="auto">{{ cell.caption }}</div>{% endif %}
      {% if cell.badge %}<div class="badge {{ cell.level }}">{{ cell.badge }}</div>{% endif %}</div>
    {% else %}<div class="cell empty"></div>{% endif %}
    {% endfor %}
  </div>
  {% if page.number %}<div class="folio">{{ page.number }}</div>{% endif %}
</section>
{% endfor %}
</div>
{% endfor %}
</body>
</html>
"""
)


class HtmlAlbumExporter:
    """Renders album pages to a single print-ready HTML document."""

    def __init__(self) -> None:
        """Compile the embedded Jinja2 template (autoescaping enabled)."""
        environment = Environment(
            autoescape=select_autoescape(default=True, default_for_string=True),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self._template = environment.from_string(_TEMPLATE)

    def render(
        self,
        pages: Sequence[AlbumPage],
        photos_by_id: dict[str, PhotoItem],
        root: Path,
        options: ExportOptions,
        *,
        output_dir: Path | None = None,
    ) -> str:
        """Return the album as an HTML document string.

        Args:
            pages: Pages in print order.
            photos_by_id: Lookup for the photos referenced by the pages.
            root: Project folder the photos live in.
            options: Title, format and image handling.
            output_dir: Folder the HTML will be saved in; linked image paths
                are made relative to it (defaults to ``root``).

        Returns:
            A complete HTML5 document.
        """
        if options.embed_images:
            source = self._embedded_source(root, options.max_edge_px)
        else:
            source = self._linked_source(root, output_dir or root, options.max_edge_px)
        return self._render(pages, photos_by_id, options, source, standalone=True)

    def render_preview(
        self,
        page: AlbumPage,
        photos_by_id: dict[str, PhotoItem],
        options: ExportOptions,
        image_source: ImageSource,
    ) -> str:
        """Render one page for on-screen preview (no cover, no page gap).

        Args:
            page: Page to preview.
            photos_by_id: Lookup for the page's photos.
            options: Supplies the page format and crop mode.
            image_source: Returns a lightweight ``src`` (e.g. a thumbnail).

        Returns:
            A complete HTML5 document sized to fit its viewport.
        """
        return self._render([page], photos_by_id, options, image_source, standalone=False)

    def export(
        self,
        pages: Sequence[AlbumPage],
        photos_by_id: dict[str, PhotoItem],
        root: Path,
        options: ExportOptions,
        output_path: Path,
    ) -> Path:
        """Write the album to ``output_path``.

        Args:
            pages: Pages in print order.
            photos_by_id: Lookup for the photos referenced by the pages.
            root: Project folder the photos live in.
            options: Title, format and image handling.
            output_path: Destination ``.html`` file (parents are created).

        Returns:
            ``output_path``.
        """
        output_path.parent.mkdir(parents=True, exist_ok=True)
        document = self.render(pages, photos_by_id, root, options, output_dir=output_path.parent)
        output_path.write_text(document, encoding="utf-8")
        return output_path

    def print_quality(
        self,
        pages: Sequence[AlbumPage],
        photos_by_id: dict[str, PhotoItem],
        options: ExportOptions,
    ) -> list[PrintQuality]:
        """Print resolution of every photo at the size it has on its page.

        Args:
            pages: Pages in print order.
            photos_by_id: Lookup for the photos referenced by the pages.
            options: Supplies the page format and crop mode.

        Returns:
            One entry per placed photo, in page order.
        """
        page_w, page_h = options.page_size.dimensions_mm
        report: list[PrintQuality] = []
        for number, page in enumerate(pages, start=1):
            sizes = cell_sizes_mm(page.template, page_w, page_h, bool(page.chapter_title))
            index = 0
            for photo_id in page.photo_ids[: page.template.capacity]:
                photo = photos_by_id.get(photo_id)
                if photo is None:
                    continue
                dpi = effective_dpi(photo, sizes[index], options.crop_to_fill)
                report.append(PrintQuality(number, photo_id, photo.name, dpi, print_level(dpi)))
                index += 1
        return report

    def export_portable(
        self,
        pages: Sequence[AlbumPage],
        photos_by_id: dict[str, PhotoItem],
        root: Path,
        options: ExportOptions,
        folder: Path,
    ) -> Path:
        """Write a self-contained album folder: ``album.html`` plus ``images/``.

        Each photo is resized to what its page needs at ``options.print_dpi``
        (never enlarged) and saved as a print-ready JPEG; the HTML links them by
        relative path, so the folder can be copied, zipped or mailed as it is.
        The originals are not touched.

        Args:
            pages: Pages in print order.
            photos_by_id: Lookup for the photos referenced by the pages.
            root: Project folder the photos live in.
            options: Title, format, print resolution and extras.
            folder: Destination folder (created; old album files in it are replaced).

        Returns:
            Path of ``album.html`` inside ``folder``.
        """
        page_w, page_h = options.page_size.dimensions_mm
        image_dir = folder / PORTABLE_IMAGE_DIR
        # Only a folder we exported before may be cleaned up afterwards.
        ours = is_exported_album(folder)
        image_dir.mkdir(parents=True, exist_ok=True)
        (folder / EXPORT_MARKER).touch()

        # The largest size each photo needs over all places it appears.
        needed: dict[str, float] = {}
        for page in pages:
            sizes = cell_sizes_mm(page.template, page_w, page_h, bool(page.chapter_title))
            index = 0
            for photo_id in page.photo_ids[: page.template.capacity]:
                photo = photos_by_id.get(photo_id)
                if photo is None:
                    continue
                per_pixel = millimetres_per_pixel(photo, sizes[index], options.crop_to_fill)
                needed[photo_id] = min(needed.get(photo_id, math.inf), per_pixel)
                index += 1

        cover = photos_by_id.get(options.cover_photo_id) if options.include_cover else None
        if cover is not None:
            cell = (page_w * _COVER_PHOTO_SHARE[0], page_h * _COVER_PHOTO_SHARE[1])
            per_pixel = millimetres_per_pixel(cover, cell, crop=True)
            needed[cover.photo_id] = min(needed.get(cover.photo_id, per_pixel), per_pixel)

        written: dict[str, str] = {}
        target_mm_per_pixel = _MM_PER_INCH / max(options.print_dpi, 1)
        for number, photo_id in enumerate(needed, start=1):
            photo = photos_by_id[photo_id]
            # Fewer pixels than the page needs at the target dpi: keep them all.
            factor = min(1.0, needed[photo_id] / target_mm_per_pixel)
            edge = max(16, math.ceil(photo.long_edge * factor))
            try:
                image = load_upright_rgb(photo.absolute_path(root), edge)
            except (OSError, ValueError):
                continue
            filename = f"{number:03d}_{_safe_stem(photo.name)}.jpg"
            (image_dir / filename).write_bytes(encode_jpeg(image, _PRINT_JPEG_QUALITY))
            written[photo_id] = f"{PORTABLE_IMAGE_DIR}/{filename}"

        def source(photo: PhotoItem) -> str:
            return written.get(photo.photo_id, "")

        document = self._render(pages, photos_by_id, options, source, standalone=True)
        target = folder / PORTABLE_HTML_NAME
        target.write_text(document, encoding="utf-8")
        if ours:
            self._remove_stale_images(image_dir, set(written.values()))
        return target

    @staticmethod
    def _remove_stale_images(image_dir: Path, current: set[str]) -> None:
        """Delete images of an earlier export that are not in the album any more.

        Otherwise a photo taken out of the album would still travel with the
        folder. Only names this exporter writes are touched.
        """
        for path in image_dir.iterdir():
            exported = _EXPORTED_IMAGE.fullmatch(path.name)
            if exported and f"{PORTABLE_IMAGE_DIR}/{path.name}" not in current:
                path.unlink(missing_ok=True)

    def _render(
        self,
        pages: Sequence[AlbumPage],
        photos_by_id: dict[str, PhotoItem],
        options: ExportOptions,
        image_source: ImageSource,
        *,
        standalone: bool,
    ) -> str:
        """Build the template context and render it."""
        page_w, page_h = options.page_size.dimensions_mm
        used: list[PhotoItem] = []
        rendered_pages: list[dict[str, object]] = []

        for number, page in enumerate(pages, start=1):
            cells: list[dict[str, str]] = []
            sizes = cell_sizes_mm(page.template, page_w, page_h, bool(page.chapter_title))
            for photo_id in page.photo_ids[: page.template.capacity]:
                photo = photos_by_id.get(photo_id)
                if photo is None:
                    continue
                used.append(photo)
                cell: dict[str, str] = {
                    "src": image_source(photo),
                    "alt": photo.name,
                    # Keep people's heads in frame when the cell crops the photo.
                    "position": f"{photo.focal_x:.1f}% {photo.focal_y:.1f}%",
                    "caption": self._caption(photo, options),
                    "badge": "",
                    "level": "",
                }
                if options.quality_badges:
                    dpi = effective_dpi(photo, sizes[len(cells)], options.crop_to_fill)
                    cell["badge"] = f"{dpi} dpi"
                    cell["level"] = print_level(dpi).value
                cells.append(cell)
            while len(cells) < page.template.capacity:
                cells.append(
                    {
                        "src": "",
                        "alt": "",
                        "position": _CENTER,
                        "caption": "",
                        "badge": "",
                        "level": "",
                    }
                )
            rendered_pages.append(
                {
                    "template": page.template.value,
                    "chapter_title": (
                        event_label(page.chapter_title, options.language)
                        if page.chapter_title
                        else None
                    ),
                    "cells": cells,
                    "number": number if standalone else None,
                }
            )

        cover = None
        if standalone and options.include_cover:
            cover = {"subtitle": self._cover_subtitle(used, options.language)}
            picture = photos_by_id.get(options.cover_photo_id)
            if picture is not None:
                cover["src"] = image_source(picture)
                cover["position"] = f"{picture.focal_x:.1f}% {picture.focal_y:.1f}%"
        # The preview shows the page as it looks after trimming.
        bleed = max(options.bleed_mm, 0) if standalone else 0
        return self._template.render(
            title=options.title,
            lang=options.language,
            sheet_w=page_w + 2 * bleed,
            sheet_h=page_h + 2 * bleed,
            padding=_PAGE_PADDING_MM + bleed,
            bleed=bleed,
            cover_share=_COVER_PHOTO_SHARE,
            fit_w=(47 if options.spreads else 94) if standalone else 100,
            fit_h=10_000 if standalone else 100,
            page_gap=8 if standalone else 0,
            desk_color="#3b3f45" if standalone else "transparent",
            crop_to_fill=options.crop_to_fill,
            cover=cover,
            groups=self._group_pages(rendered_pages, options),
        )

    @staticmethod
    def _caption(photo: PhotoItem, options: ExportOptions) -> str:
        """The user's own caption, else (when switched on) the date and file name."""
        if photo.caption:
            return photo.caption
        if options.captions:
            return f"{format_date(photo.captured_at, options.language)} · {photo.name}"
        return ""

    @staticmethod
    def _group_pages(pages: list[dict[str, object]], options: ExportOptions) -> list[list[dict]]:
        """Arrange pages as single pages, or as two-page spreads with optional lone ends."""
        if not options.spreads:
            return [[page] for page in pages]
        groups: list[list[dict]] = []
        start, end = 0, len(pages)
        if options.lone_first and pages:
            groups.append([pages[0]])
            start = 1
        last = None
        if options.lone_last and end > start:
            end -= 1
            last = pages[end]
        middle = pages[start:end]
        groups.extend(middle[i : i + 2] for i in range(0, len(middle), 2))
        if last is not None:
            groups.append([last])
        return groups

    @staticmethod
    def _cover_subtitle(photos: Sequence[PhotoItem], language: str = "en") -> str:
        """Describe the album on the cover: date range and photo count."""
        hebrew = language == "he"
        if not photos:
            return "אלבום ריק" if hebrew else "Empty album"
        first: datetime = min(p.captured_at for p in photos)
        last: datetime = max(p.captured_at for p in photos)
        if first.date() == last.date():
            dates = format_date(first, language)
        else:
            dates = f"{format_date(first, language)} – {format_date(last, language)}"
        if hebrew:
            noun = "תמונה" if len(photos) == 1 else "תמונות"
        else:
            noun = "photo" if len(photos) == 1 else "photos"
        return f"{dates} · {len(photos)} {noun}"

    @staticmethod
    def _embedded_source(root: Path, max_edge_px: int) -> ImageSource:
        """Image source that inlines a resized base64 JPEG."""

        def source(photo: PhotoItem) -> str:
            try:
                image = load_upright_rgb(photo.absolute_path(root), max_edge_px)
            except (OSError, ValueError):
                return ""
            return jpeg_data_uri(encode_jpeg(image, _EMBED_JPEG_QUALITY))

        return source

    @staticmethod
    def _linked_source(root: Path, output_dir: Path, max_edge_px: int) -> ImageSource:
        """Image source that links the original file by relative URL."""
        embedded = HtmlAlbumExporter._embedded_source(root, max_edge_px)

        def source(photo: PhotoItem) -> str:
            if Path(photo.name).suffix.lower() in _NOT_FOR_BROWSERS:
                return embedded(photo)
            absolute = photo.absolute_path(root)
            try:
                relative = os.path.relpath(absolute, output_dir)
            except ValueError:
                # Different drive on Windows: fall back to a file URI.
                return absolute.as_uri()
            return quote(Path(relative).as_posix())

        return source
