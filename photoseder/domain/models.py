"""Domain models for PhotoSeder.

Design notes:
    * Every model is a ``@dataclass(slots=True)`` with explicit ``to_dict`` /
      ``from_dict`` methods, so the whole :class:`ProjectState` serializes to
      plain JSON without reflection or third-party libraries.
    * A photo is identified by a stable ``photo_id`` rather than by its path.
      The organizer may move files, so album pages, clusters and the undo
      journal reference the id while ``rel_path`` tracks the current location
      relative to the project root (POSIX separators, Unicode-safe).
    * Raw measurements (Laplacian variance, histogram statistics, face boxes)
      are stored next to the normalized scores. Changing a threshold in the UI
      therefore re-scores the library instantly without re-reading any image.
    * Manual decisions are protected by ``*_locked`` flags so automatic
      re-scoring never overwrites what the user chose.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from photoseder.domain.enums import (
    FileActionMode,
    LayoutTemplate,
    OrganizationStrategy,
    Orientation,
    RejectionCategory,
    SceneType,
)

type JsonDict = dict[str, Any]
type Fingerprint = tuple[int, int]
"""``(size_bytes, mtime_ns)`` — cheap change detector for cached analysis."""

STATE_SCHEMA_VERSION = 1

#: Version of the pixel measurements (blur, exposure, faces, hash...). Raise it
#: whenever the analyzer measures something differently: cached measurements
#: from an older version are then re-read from the images instead of reused.
#: 2: capture dates also come from Google Takeout files and file names.
ANALYSIS_VERSION = 2

IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif"}
)
"""Lower-case file suffixes treated as photos (HEIC needs ``pillow-heif``)."""

JPEG_EXTENSIONS: frozenset[str] = frozenset({".jpg", ".jpeg"})
#: Files that belong with photos but are not analyzed: videos (including the clip
#: of a live photo), camera RAW files and ``.xmp`` sidecars.
VIDEO_EXTENSIONS: frozenset[str] = frozenset({".mp4", ".mov", ".m4v", ".avi", ".mts", ".3gp"})
RAW_EXTENSIONS: frozenset[str] = frozenset(
    {".dng", ".cr2", ".cr3", ".nef", ".arw", ".raf", ".orf", ".rw2"}
)
COMPANION_EXTENSIONS: frozenset[str] = VIDEO_EXTENSIONS | RAW_EXTENSIONS | frozenset({".xmp"})
"""Suffixes that support lossless EXIF injection via ``piexif``."""


PRINT_DPI_GOOD = 300
"""DPI that gives a crisp print."""
PRINT_DPI_MIN = 150
"""DPI below which a print looks visibly soft."""


@dataclass(frozen=True, slots=True)
class PrintSize:
    """A standard print size, with the long side first."""

    name: str
    long_cm: float
    short_cm: float


PRINT_SIZES: tuple[PrintSize, ...] = (
    PrintSize("10x15", 15.0, 10.0),
    PrintSize("13x18", 18.0, 13.0),
    PrintSize("A5", 21.0, 14.8),
    PrintSize("A4", 29.7, 21.0),
    PrintSize("A3", 42.0, 29.7),
    PrintSize("50x70", 70.0, 50.0),
)
"""Standard print sizes, smallest first."""


def new_id() -> str:
    """Return a short random identifier (12 hex characters)."""
    return uuid.uuid4().hex[:12]


@dataclass(slots=True)
class AnalysisConfig:
    """User-tunable thresholds for scoring, deduplication and layout.

    Attributes:
        blur_threshold: Laplacian variance below which a photo is considered
            blurry. Sharpness is ``min(1, variance / (3 * blur_threshold))``,
            so the threshold itself maps to a sharpness score of 0.33.
        reject_threshold: Overall score below which a photo is rejected.
        exposure_gate: Exposure score below which a photo is rejected even if
            the weighted overall score would pass.
        resolution_target_mp: Megapixels that earn the full resolution score.
        portrait_face_ratio: Minimum total face area / image area for 1-2
            faces to count as a portrait instead of a group shot.
        landscape_min_sharpness: Minimum sharpness for a faceless horizontal
            photo to be classified as a landscape.
        burst_window_seconds: Maximum time gap between consecutive burst shots.
        burst_hamming_distance: Maximum dHash distance between burst shots.
        similar_anywhere: Also treat look-alike photos as duplicates when they
            were taken far apart in time (not only within the burst window).
        event_gap_hours: Time gap that starts a new event cluster.
        hero_threshold: Minimum overall score for a ``HERO_SINGLE`` page.
        eyes_check_min_face: Smallest face, as a share of the photo, on which
            the eyes are checked. ``0`` switches the eye check off. Tiny
            "faces" (often false detections in scenery) are ignored.
        eyes_check_strict: Also flag a face as having closed eyes when only
            one eye was found (default: only when none was found).
        hero_min_print_score: Minimum :attr:`PhotoItem.print_score` (how large
            the photo can be printed) for a ``HERO_SINGLE`` page; a photo with
            too few pixels is never blown up to a full page.
    """

    blur_threshold: float = 100.0
    reject_threshold: float = 0.40
    exposure_gate: float = 0.40
    resolution_target_mp: float = 8.0
    portrait_face_ratio: float = 0.04
    landscape_min_sharpness: float = 0.5
    burst_window_seconds: float = 15.0
    burst_hamming_distance: int = 6
    similar_anywhere: bool = False
    event_gap_hours: float = 3.0
    hero_threshold: float = 0.82
    hero_min_print_score: float = 0.25
    eyes_check_min_face: float = 0.04
    eyes_check_strict: bool = False

    def to_dict(self) -> JsonDict:
        """Serialize to a JSON-compatible dictionary."""
        return {name: getattr(self, name) for name in self.__slots__}

    def fingerprint(self) -> str:
        """Deterministic SHA-256 of every parameter that shapes the decisions.

        Two configs with the same fingerprint always give the same scores,
        burst groups and events, so a fingerprint that matches the stored one
        means nothing needs to be recomputed.
        """
        payload = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @classmethod
    def from_dict(cls, data: JsonDict) -> AnalysisConfig:
        """Build a config from a dictionary, ignoring unknown keys."""
        return cls(**{k: v for k, v in data.items() if k in cls.__slots__})


@dataclass(slots=True)
class FaceBox:
    """One detected face in normalized image coordinates.

    Attributes:
        x: Left edge as a fraction of image width.
        y: Top edge as a fraction of image height.
        width: Box width as a fraction of image width.
        height: Box height as a fraction of image height.
        eyes_detected: Number of eyes found inside the face (capped at 2).
    """

    x: float
    y: float
    width: float
    height: float
    eyes_detected: int

    @property
    def area_ratio(self) -> float:
        """Face area as a fraction of the image area."""
        return self.width * self.height

    def to_dict(self) -> JsonDict:
        """Serialize to a JSON-compatible dictionary."""
        return {
            "x": round(self.x, 4),
            "y": round(self.y, 4),
            "width": round(self.width, 4),
            "height": round(self.height, 4),
            "eyes_detected": self.eyes_detected,
        }

    @classmethod
    def from_dict(cls, data: JsonDict) -> FaceBox:
        """Deserialize from :meth:`to_dict` output."""
        return cls(
            x=float(data["x"]),
            y=float(data["y"]),
            width=float(data["width"]),
            height=float(data["height"]),
            eyes_detected=int(data["eyes_detected"]),
        )


@dataclass(slots=True)
class QualityMetrics:
    """Raw measurements and the normalized scores derived from them.

    The ``laplacian_variance`` .. ``faces`` fields are *measurements* taken
    from pixels once. The remaining fields are *scores* in ``[0, 1]`` that the
    analyzer recomputes from the measurements whenever the config changes.
    """

    laplacian_variance: float = 0.0
    mean_luminance: float = 0.0
    rms_contrast: float = 0.0
    clipped_low: float = 0.0
    clipped_high: float = 0.0
    faces: list[FaceBox] = field(default_factory=list)

    sharpness: float = 0.0
    exposure: float = 0.0
    resolution: float = 0.0
    eyes_open: float = 1.0
    overall_score: float = 0.0

    def eye_check_faces(self, config: AnalysisConfig) -> list[FaceBox]:
        """Faces large enough for the eye check (none when it is switched off)."""
        if config.eyes_check_min_face <= 0:
            return []
        return [face for face in self.faces if face.area_ratio >= config.eyes_check_min_face]

    @property
    def face_count(self) -> int:
        """Number of detected faces."""
        return len(self.faces)

    @property
    def face_area_ratio(self) -> float:
        """Total face bounding-box area divided by the image area."""
        return sum(face.area_ratio for face in self.faces)

    def to_dict(self) -> JsonDict:
        """Serialize to a JSON-compatible dictionary."""
        return {
            "laplacian_variance": round(self.laplacian_variance, 3),
            "mean_luminance": round(self.mean_luminance, 3),
            "rms_contrast": round(self.rms_contrast, 3),
            "clipped_low": round(self.clipped_low, 5),
            "clipped_high": round(self.clipped_high, 5),
            "faces": [face.to_dict() for face in self.faces],
            "sharpness": round(self.sharpness, 4),
            "exposure": round(self.exposure, 4),
            "resolution": round(self.resolution, 4),
            "eyes_open": round(self.eyes_open, 4),
            "overall_score": round(self.overall_score, 4),
        }

    @classmethod
    def from_dict(cls, data: JsonDict) -> QualityMetrics:
        """Deserialize from :meth:`to_dict` output."""
        return cls(
            laplacian_variance=float(data.get("laplacian_variance", 0.0)),
            mean_luminance=float(data.get("mean_luminance", 0.0)),
            rms_contrast=float(data.get("rms_contrast", 0.0)),
            clipped_low=float(data.get("clipped_low", 0.0)),
            clipped_high=float(data.get("clipped_high", 0.0)),
            faces=[FaceBox.from_dict(f) for f in data.get("faces", [])],
            sharpness=float(data.get("sharpness", 0.0)),
            exposure=float(data.get("exposure", 0.0)),
            resolution=float(data.get("resolution", 0.0)),
            eyes_open=float(data.get("eyes_open", 1.0)),
            overall_score=float(data.get("overall_score", 0.0)),
        )


def focal_point(faces: list[FaceBox]) -> tuple[float, float]:
    """Where the people are in a photo, as ``(x, y)`` percentages in ``0..100``.

    The centre of every face, weighted by face size, so a big face counts more
    than a small one. A photo without faces has no focal point of its own and
    returns the middle, ``(50.0, 50.0)``.
    """
    total = sum(face.width * face.height for face in faces)
    if not faces or total <= 0:
        return 50.0, 50.0
    x = sum((face.x + face.width / 2) * face.width * face.height for face in faces) / total
    y = sum((face.y + face.height / 2) * face.width * face.height for face in faces) / total
    return round(min(max(x, 0.0), 1.0) * 100, 1), round(min(max(y, 0.0), 1.0) * 100, 1)


@dataclass(slots=True)
class PhotoItem:
    """One analyzed photo and every decision made about it.

    Attributes:
        photo_id: Stable identifier that survives file moves.
        rel_path: Current location relative to the project root (POSIX form).
        size_bytes: File size at analysis time (fingerprint part 1).
        mtime_ns: File modification time in ns (fingerprint part 2).
        captured_at: EXIF ``DateTimeOriginal`` or the file mtime as fallback.
        width: Display width in pixels after EXIF orientation.
        height: Display height in pixels after EXIF orientation.
        orientation: Horizontal, vertical or square.
        metrics: Raw measurements and normalized scores.
        dhash: 64-bit difference hash used for burst detection.
        scene: Effective scene type (automatic unless ``scene_locked``).
        star_rating: Effective rating 1-5 (automatic unless ``rating_locked``).
        is_selected: ``True`` when the photo is a keeper.
        rejection_category: Why the photo is not a keeper.
        rejection_reason: Human-readable explanation of the rejection.
        burst_id: Identifier shared by all members of one burst, if any.
        cluster_id: Event cluster the photo belongs to.
        scene_locked: The user overrode the scene type.
        rating_locked: The user overrode the star rating.
        selection_locked: The user overrode keep/reject.
        fitted: The choice was made to reach the album size, not for this photo in
            particular, so another change of size may turn it around.
        focal_x: Horizontal position of the faces, ``0..100`` (``50`` when none).
        focal_y: Vertical position of the faces, ``0..100`` (``50`` when none).
        focal_locked: The user chose the part of the photo to keep when cropping.
        caption: Text the user wrote for the photo; printed in the album.
        decided_at: When the user last decided something about the photo (Unix
            time, ``0`` = never). When the same photo is known to the main folder
            and to a day folder, the newer decision wins.
    """

    photo_id: str
    rel_path: str
    size_bytes: int
    mtime_ns: int
    captured_at: datetime
    width: int
    height: int
    orientation: Orientation
    metrics: QualityMetrics
    dhash: int = 0
    scene: SceneType = SceneType.GENERAL
    star_rating: int = 1
    is_selected: bool = True
    rejection_category: RejectionCategory = RejectionCategory.NONE
    rejection_reason: str | None = None
    burst_id: str | None = None
    cluster_id: str | None = None
    scene_locked: bool = False
    rating_locked: bool = False
    selection_locked: bool = False
    fitted: bool = False
    focal_x: float = 50.0
    focal_y: float = 50.0
    focal_locked: bool = False
    caption: str = ""
    decided_at: float = 0.0

    @property
    def is_pinned(self) -> bool:
        """Whether the user decided about this very photo; fitting leaves it alone."""
        return self.selection_locked and not self.fitted

    @property
    def fingerprint(self) -> Fingerprint:
        """``(size_bytes, mtime_ns)`` used to detect modified files."""
        return (self.size_bytes, self.mtime_ns)

    @property
    def name(self) -> str:
        """File name without directories."""
        return self.rel_path.rsplit("/", 1)[-1]

    @property
    def aspect_ratio(self) -> float:
        """Display width divided by display height."""
        return self.width / self.height if self.height else 1.0

    @property
    def megapixels(self) -> float:
        """Resolution in megapixels."""
        return self.width * self.height / 1_000_000

    @property
    def long_edge(self) -> int:
        """Longer side in pixels."""
        return max(self.width, self.height)

    @property
    def short_edge(self) -> int:
        """Shorter side in pixels."""
        return min(self.width, self.height)

    def max_print_cm(self, dpi: int = PRINT_DPI_GOOD) -> tuple[float, float]:
        """Largest ``(long, short)`` print size in cm at the given DPI."""
        factor = 2.54 / dpi
        return (self.long_edge * factor, self.short_edge * factor)

    @property
    def print_size(self) -> PrintSize | None:
        """Largest standard print that stays sharp enough (see :data:`PRINT_SIZES`).

        Returns ``None`` when even the smallest standard print would look soft.
        """
        long_cm, short_cm = self.max_print_cm(PRINT_DPI_MIN)
        fitting = [s for s in PRINT_SIZES if s.long_cm <= long_cm and s.short_cm <= short_cm]
        return fitting[-1] if fitting else None

    @property
    def print_score(self) -> float:
        """0-1 score for how large the photo can be printed.

        ``1.0`` means a sharp A3 print (300 DPI-ish), ``0.0`` means it is too small
        for even a 10x15 print.
        """
        long_cm, short_cm = self.max_print_cm(PRINT_DPI_GOOD)
        target = PRINT_SIZES[-2]  # A3
        return round(min(1.0, (long_cm / target.long_cm + short_cm / target.short_cm) / 2), 3)

    def absolute_path(self, root: Path) -> Path:
        """Resolve the photo's current location under ``root``."""
        return root / Path(*self.rel_path.split("/"))

    def to_dict(self) -> JsonDict:
        """Serialize to a JSON-compatible dictionary."""
        return {
            "photo_id": self.photo_id,
            "rel_path": self.rel_path,
            "size_bytes": self.size_bytes,
            "mtime_ns": self.mtime_ns,
            "captured_at": self.captured_at.isoformat(),
            "width": self.width,
            "height": self.height,
            "orientation": self.orientation.value,
            "metrics": self.metrics.to_dict(),
            "dhash": f"{self.dhash:016x}",
            "scene": self.scene.value,
            "star_rating": self.star_rating,
            "is_selected": self.is_selected,
            "rejection_category": self.rejection_category.value,
            "rejection_reason": self.rejection_reason,
            "burst_id": self.burst_id,
            "cluster_id": self.cluster_id,
            "scene_locked": self.scene_locked,
            "rating_locked": self.rating_locked,
            "selection_locked": self.selection_locked,
            "fitted": self.fitted,
            "focal_x": self.focal_x,
            "focal_y": self.focal_y,
            "focal_locked": self.focal_locked,
            "caption": self.caption,
            "decided_at": self.decided_at,
        }

    @classmethod
    def from_dict(cls, data: JsonDict) -> PhotoItem:
        """Deserialize from :meth:`to_dict` output."""
        metrics = QualityMetrics.from_dict(data["metrics"])
        # Older states have no focal point; the stored faces still give it.
        fallback_x, fallback_y = focal_point(metrics.faces)
        return cls(
            photo_id=str(data["photo_id"]),
            rel_path=str(data["rel_path"]),
            size_bytes=int(data["size_bytes"]),
            mtime_ns=int(data["mtime_ns"]),
            captured_at=datetime.fromisoformat(data["captured_at"]),
            width=int(data["width"]),
            height=int(data["height"]),
            orientation=Orientation(data["orientation"]),
            metrics=metrics,
            dhash=int(data.get("dhash", "0"), 16),
            scene=SceneType(data.get("scene", SceneType.GENERAL.value)),
            star_rating=int(data.get("star_rating", 1)),
            is_selected=bool(data.get("is_selected", True)),
            rejection_category=RejectionCategory(
                data.get("rejection_category", RejectionCategory.NONE.value)
            ),
            rejection_reason=data.get("rejection_reason"),
            burst_id=data.get("burst_id"),
            cluster_id=data.get("cluster_id"),
            scene_locked=bool(data.get("scene_locked", False)),
            rating_locked=bool(data.get("rating_locked", False)),
            selection_locked=bool(data.get("selection_locked", False)),
            fitted=bool(data.get("fitted", False)),
            focal_x=float(data.get("focal_x", fallback_x)),
            focal_y=float(data.get("focal_y", fallback_y)),
            focal_locked=bool(data.get("focal_locked", False)),
            caption=str(data.get("caption", "")),
            decided_at=float(data.get("decided_at", 0.0)),
        )


@dataclass(slots=True)
class EventCluster:
    """A chronological chapter of photos (one event or part of a day)."""

    cluster_id: str
    title: str
    start: datetime
    end: datetime
    photo_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> JsonDict:
        """Serialize to a JSON-compatible dictionary."""
        return {
            "cluster_id": self.cluster_id,
            "title": self.title,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "photo_ids": list(self.photo_ids),
        }

    @classmethod
    def from_dict(cls, data: JsonDict) -> EventCluster:
        """Deserialize from :meth:`to_dict` output."""
        return cls(
            cluster_id=str(data["cluster_id"]),
            title=str(data["title"]),
            start=datetime.fromisoformat(data["start"]),
            end=datetime.fromisoformat(data["end"]),
            photo_ids=[str(p) for p in data.get("photo_ids", [])],
        )


@dataclass(slots=True)
class AlbumPage:
    """One album page: an ordered list of photos and a layout template.

    Attributes:
        page_id: Stable identifier for UI widgets.
        template: CSS Grid layout used to render the page.
        photo_ids: Photos in slot order (slot 0 is the dominant slot).
        cluster_id: Chapter the page was generated from, if any.
        chapter_title: Heading printed on the first page of a chapter.
        template_locked: The user picked the template; automatic
            recalculation keeps it while it can still hold the photos.
    """

    page_id: str
    template: LayoutTemplate
    photo_ids: list[str] = field(default_factory=list)
    cluster_id: str | None = None
    chapter_title: str | None = None
    template_locked: bool = False

    def to_dict(self) -> JsonDict:
        """Serialize to a JSON-compatible dictionary."""
        return {
            "page_id": self.page_id,
            "template": self.template.value,
            "photo_ids": list(self.photo_ids),
            "cluster_id": self.cluster_id,
            "chapter_title": self.chapter_title,
            "template_locked": self.template_locked,
        }

    @classmethod
    def from_dict(cls, data: JsonDict) -> AlbumPage:
        """Deserialize from :meth:`to_dict` output."""
        return cls(
            page_id=str(data["page_id"]),
            template=LayoutTemplate(data["template"]),
            photo_ids=[str(p) for p in data.get("photo_ids", [])],
            cluster_id=data.get("cluster_id"),
            chapter_title=data.get("chapter_title"),
            template_locked=bool(data.get("template_locked", False)),
        )


@dataclass(slots=True)
class OrganizeOptions:
    """Extra switches for an organization batch.

    Attributes:
        max_per_folder: Upper bound of photos placed in each destination
            folder; the best-scoring photos are chosen and the rest stay where
            they are. ``None`` means no limit. Not applied to rejected folders.
        rename_by_date: Rename every moved/copied file to its capture time,
            ``YYYY-MM-DD_HH-MM-SS.ext``, so the files sort and filter by date.
        keep_original_name: With ``rename_by_date``, append the old name:
            ``YYYY-MM-DD_HH-MM-SS_IMG_1234.ext``.
        include_companions: Also move/copy videos, RAW files and ``.xmp``
            sidecars that belong with the photos: files with the same name
            stem as a photo follow it (and are renamed along with it); with
            ``BY_EVENT`` and ``BY_DAY`` other videos and RAW files are placed by
            their file timestamp. They are journaled, so undo returns them too.
        number_in_page: ``BY_PAGE`` only: prefix every file name with its position
            on the page (``01_``, ``02_``...), so a folder lists the photos in page order.
        page_folders: ``BY_PAGE`` only: ``photo_id -> folder`` (relative to the
            project) for every photo that is on an album page. Filled in by the
            pipeline from the album.
        page_positions: ``BY_PAGE`` only: ``photo_id -> 1-based position on its
            page``; used for the ``NN_`` prefix.
        custom_names: ``RENAME_BY_DATE`` only: ``photo_id -> new file name`` (without
            the extension). When given, only those photos are renamed, to exactly
            these names, instead of by date.
    """

    max_per_folder: int | None = None
    rename_by_date: bool = False
    keep_original_name: bool = False
    include_companions: bool = False
    number_in_page: bool = False
    page_folders: dict[str, str] = field(default_factory=dict)
    page_positions: dict[str, int] = field(default_factory=dict)
    custom_names: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class FileTransaction:
    """One planned or executed file operation.

    Attributes:
        photo_id: Photo the operation applies to.
        source: Absolute source path.
        destination: Absolute destination path.
        mode: Move, copy or hardlink.
        executed: ``True`` once the operation succeeded on disk.
        note: Planner or executor remark (e.g. a fallback or an error).
        dest_inode: Inode of the destination right after execution; undo only
            deletes a copy/hardlink that is still this exact file.
        dest_size: Size of the destination right after execution.
    """

    photo_id: str
    source: str
    destination: str
    mode: FileActionMode
    executed: bool = False
    note: str = ""
    dest_inode: int = 0
    dest_size: int = 0

    def to_dict(self) -> JsonDict:
        """Serialize to a JSON-compatible dictionary."""
        return {
            "photo_id": self.photo_id,
            "source": self.source,
            "destination": self.destination,
            "mode": self.mode.value,
            "executed": self.executed,
            "note": self.note,
            "dest_inode": self.dest_inode,
            "dest_size": self.dest_size,
        }

    @classmethod
    def from_dict(cls, data: JsonDict) -> FileTransaction:
        """Deserialize from :meth:`to_dict` output."""
        return cls(
            photo_id=str(data["photo_id"]),
            source=str(data["source"]),
            destination=str(data["destination"]),
            mode=FileActionMode(data["mode"]),
            executed=bool(data.get("executed", False)),
            note=str(data.get("note", "")),
            dest_inode=int(data.get("dest_inode", 0)),
            dest_size=int(data.get("dest_size", 0)),
        )


@dataclass(slots=True)
class OperationBatch:
    """A journaled group of file transactions that is undone as one unit.

    Attributes:
        batch_id: Identifier of the batch.
        created_at: When the batch was planned.
        strategy: Organization strategy that produced the batch.
        mode: Requested file action mode.
        transactions: Operations in execution order.
        created_dirs: Directories created by the batch (absolute paths), so
            undo can remove them again when they are empty.
        dry_run: ``True`` when nothing was written to disk.
    """

    batch_id: str
    created_at: datetime
    strategy: OrganizationStrategy
    mode: FileActionMode
    transactions: list[FileTransaction] = field(default_factory=list)
    created_dirs: list[str] = field(default_factory=list)
    dry_run: bool = False

    @property
    def executed_count(self) -> int:
        """Number of transactions that succeeded on disk."""
        return sum(1 for t in self.transactions if t.executed)

    def to_dict(self) -> JsonDict:
        """Serialize to a JSON-compatible dictionary."""
        return {
            "batch_id": self.batch_id,
            "created_at": self.created_at.isoformat(),
            "strategy": self.strategy.value,
            "mode": self.mode.value,
            "transactions": [t.to_dict() for t in self.transactions],
            "created_dirs": list(self.created_dirs),
        }

    @classmethod
    def from_dict(cls, data: JsonDict) -> OperationBatch:
        """Deserialize from :meth:`to_dict` output."""
        return cls(
            batch_id=str(data["batch_id"]),
            created_at=datetime.fromisoformat(data["created_at"]),
            strategy=OrganizationStrategy(data["strategy"]),
            mode=FileActionMode(data["mode"]),
            transactions=[FileTransaction.from_dict(t) for t in data.get("transactions", [])],
            created_dirs=[str(d) for d in data.get("created_dirs", [])],
        )


@dataclass(slots=True)
class ProjectState:
    """Everything PhotoSeder knows about one folder; persisted as JSON.

    Attributes:
        root: Absolute project folder (not serialized; implied by location).
        config: Thresholds the scores were computed with.
        photos: Analyzed photos keyed by ``photo_id``.
        clusters: Event clusters in chronological order.
        pages: Album pages in print order.
        unreadable: Files that could not be decoded, ``rel_path -> reason``.
        updated_at: Last time the state was saved.
        config_hash: :meth:`AnalysisConfig.fingerprint` of the config the stored
            scores and decisions were computed with (empty if never scored).
        analysis_version: :data:`ANALYSIS_VERSION` the measurements came from.
        face_detector: Name of the face detector that measured the faces (empty
            in states saved before this was recorded; those used ``Haar``).
        album_title: The album's name (empty until the user sets one).
        album_goal: ``{"pages": n, "photos_per_page": m}`` the user is aiming
            for, or empty when no goal is set.
        cover_photo_id: Photo printed on the cover page (empty = text only).
    """

    root: Path
    config: AnalysisConfig = field(default_factory=AnalysisConfig)
    photos: dict[str, PhotoItem] = field(default_factory=dict)
    clusters: list[EventCluster] = field(default_factory=list)
    pages: list[AlbumPage] = field(default_factory=list)
    unreadable: dict[str, str] = field(default_factory=dict)
    updated_at: datetime = field(default_factory=datetime.now)
    config_hash: str = ""
    analysis_version: int = ANALYSIS_VERSION
    face_detector: str = ""
    album_title: str = ""
    album_goal: dict[str, int] = field(default_factory=dict)
    cover_photo_id: str = ""

    def photos_by_path(self) -> dict[str, PhotoItem]:
        """Index photos by their current relative path."""
        return {photo.rel_path: photo for photo in self.photos.values()}

    def chronological(self) -> list[PhotoItem]:
        """All photos sorted by capture time, then path (deterministic)."""
        return sorted(self.photos.values(), key=lambda p: (p.captured_at, p.rel_path))

    def cluster_by_id(self, cluster_id: str | None) -> EventCluster | None:
        """Return the cluster with the given id, if it exists."""
        return next((c for c in self.clusters if c.cluster_id == cluster_id), None)

    def to_dict(self) -> JsonDict:
        """Serialize to a JSON-compatible dictionary."""
        return {
            "schema_version": STATE_SCHEMA_VERSION,
            "updated_at": self.updated_at.isoformat(),
            "config": self.config.to_dict(),
            "photos": [photo.to_dict() for photo in self.photos.values()],
            "clusters": [cluster.to_dict() for cluster in self.clusters],
            "pages": [page.to_dict() for page in self.pages],
            "unreadable": dict(self.unreadable),
            "config_hash": self.config_hash,
            "analysis_version": self.analysis_version,
            "face_detector": self.face_detector,
            "album_title": self.album_title,
            "album_goal": dict(self.album_goal),
            "cover_photo_id": self.cover_photo_id,
        }

    @classmethod
    def from_dict(cls, root: Path, data: JsonDict) -> ProjectState:
        """Deserialize from :meth:`to_dict` output.

        Raises:
            ValueError: If the schema version is not supported.
        """
        version = data.get("schema_version")
        if version != STATE_SCHEMA_VERSION:
            raise ValueError(f"Unsupported state schema version: {version!r}")
        photos = [PhotoItem.from_dict(p) for p in data.get("photos", [])]
        return cls(
            root=root,
            config=AnalysisConfig.from_dict(data.get("config", {})),
            photos={photo.photo_id: photo for photo in photos},
            clusters=[EventCluster.from_dict(c) for c in data.get("clusters", [])],
            pages=[AlbumPage.from_dict(p) for p in data.get("pages", [])],
            unreadable={str(k): str(v) for k, v in data.get("unreadable", {}).items()},
            updated_at=datetime.fromisoformat(data["updated_at"]),
            config_hash=str(data.get("config_hash", "")),
            # States written before versioning hold version-1 measurements.
            analysis_version=int(data.get("analysis_version", 1)),
            face_detector=str(data.get("face_detector", "")),
            album_title=str(data.get("album_title", "")),
            album_goal={str(k): int(v) for k, v in data.get("album_goal", {}).items()},
            cover_photo_id=str(data.get("cover_photo_id", "")),
        )
