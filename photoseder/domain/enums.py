"""Enumerations shared by every PhotoSeder layer.

All enums derive from :class:`enum.StrEnum`, so members serialize to JSON as
plain strings and round-trip through ``EnumClass(value)`` without any custom
encoder. The domain layer has no dependency on services, UI or third-party
libraries.
"""

from __future__ import annotations

from enum import StrEnum


class SceneType(StrEnum):
    """Semantic category assigned to a photo by the analyzer (or the user)."""

    LANDSCAPE = "landscape"
    PORTRAIT = "portrait"
    GROUP = "group"
    GENERAL = "general"

    @property
    def folder_name(self) -> str:
        """Folder used by the ``BY_SCENE`` organization strategy."""
        return {
            SceneType.LANDSCAPE: "Landscapes",
            SceneType.PORTRAIT: "Portraits",
            SceneType.GROUP: "Groups",
            SceneType.GENERAL: "General",
        }[self]

    @property
    def label(self) -> str:
        """Human-readable label, also used as an EXIF keyword."""
        return self.value.capitalize()


class Orientation(StrEnum):
    """Display orientation after the EXIF orientation tag has been applied."""

    HORIZONTAL = "horizontal"
    VERTICAL = "vertical"
    SQUARE = "square"


class LayoutTemplate(StrEnum):
    """Album page templates rendered as CSS Grid layouts by the exporter."""

    HERO_SINGLE = "hero_single"
    DUO_VERTICAL = "duo_vertical"
    DUO_HORIZONTAL = "duo_horizontal"
    TRIO_FEATURE = "trio_feature"
    QUAD_GRID = "quad_grid"
    FIVE_FEATURE = "five_feature"
    SIX_GRID = "six_grid"
    GRID_8 = "grid_8"
    GRID_9 = "grid_9"
    GRID_10 = "grid_10"
    GRID_12 = "grid_12"

    @property
    def capacity(self) -> int:
        """Maximum number of photos the template can display."""
        return {
            LayoutTemplate.HERO_SINGLE: 1,
            LayoutTemplate.DUO_VERTICAL: 2,
            LayoutTemplate.DUO_HORIZONTAL: 2,
            LayoutTemplate.TRIO_FEATURE: 3,
            LayoutTemplate.QUAD_GRID: 4,
            LayoutTemplate.FIVE_FEATURE: 5,
            LayoutTemplate.SIX_GRID: 6,
            LayoutTemplate.GRID_8: 8,
            LayoutTemplate.GRID_9: 9,
            LayoutTemplate.GRID_10: 10,
            LayoutTemplate.GRID_12: 12,
        }[self]

    @property
    def label(self) -> str:
        """Human-readable label for UI dropdowns."""
        return self.value.replace("_", " ").title()


class OrganizationStrategy(StrEnum):
    """Physical folder organization modes supported by the organizer."""

    BY_DAY = "by_day"
    CULL_REJECTED = "cull_rejected"
    BY_EVENT = "by_event"
    BY_SCENE = "by_scene"
    BEST_OF_HEROES = "best_of_heroes"
    BY_PAGE = "by_page"
    RENAME_BY_DATE = "rename_by_date"


class FileActionMode(StrEnum):
    """How a file reaches its destination during an organization batch."""

    MOVE = "move"
    COPY = "copy"
    HARDLINK = "hardlink"


class RejectionCategory(StrEnum):
    """Why a photo is not a keeper; drives dashboard counts and cull folders."""

    NONE = "none"
    QUALITY = "quality"
    DUPLICATE = "duplicate"
    MANUAL = "manual"


class PageSize(StrEnum):
    """Print formats supported by the HTML album exporter."""

    A4_LANDSCAPE = "a4_landscape"
    A4_PORTRAIT = "a4_portrait"
    SQUARE_20 = "square_20"
    SQUARE = "square"
    SQUARE_30 = "square_30"

    @property
    def dimensions_mm(self) -> tuple[int, int]:
        """Page ``(width, height)`` in millimetres."""
        return {
            PageSize.A4_LANDSCAPE: (297, 210),
            PageSize.A4_PORTRAIT: (210, 297),
            PageSize.SQUARE_20: (200, 200),
            PageSize.SQUARE: (210, 210),
            PageSize.SQUARE_30: (300, 300),
        }[self]

    @property
    def label(self) -> str:
        """Human-readable label for UI dropdowns."""
        return {
            PageSize.A4_LANDSCAPE: "A4 landscape (297 x 210 mm)",
            PageSize.A4_PORTRAIT: "A4 portrait (210 x 297 mm)",
            PageSize.SQUARE_20: "Square (200 x 200 mm)",
            PageSize.SQUARE: "Square (210 x 210 mm)",
            PageSize.SQUARE_30: "Square (300 x 300 mm)",
        }[self]


class MetadataTarget(StrEnum):
    """Where ratings and keywords are written."""

    EXIF = "exif"  # inside the JPEG file (rewrites the file)
    XMP = "xmp"  # ``.xmp`` sidecar files next to the images (any format, files untouched)
    BOTH = "both"


class PrintLevel(StrEnum):
    """How sharp a photo prints at the size it has in the album."""

    EXCELLENT = "excellent"  # 300 dpi or more
    GOOD = "good"  # 150 to 300 dpi: fine for a photo book
    LOW = "low"  # below 150 dpi: visibly soft when printed
