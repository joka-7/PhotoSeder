"""High-level coordinator for the PhotoSeder workflows.

:class:`Pipeline` is the only object the UI talks to. It owns the
:class:`ProjectState` for one folder and wires the services together through
the protocols in :mod:`photoseder.services.interfaces` (constructor
injection), so each service can be replaced or mocked independently.

Workflows:
    * **Step by step** — ``scan_and_analyze`` -> manual curation
      (``set_selected`` / ``set_scene`` / ``set_rating``) ->
      ``preview_organization`` / ``execute_organization`` /
      ``undo_last_organization`` -> ``write_metadata`` ->
      ``generate_chapter`` per event -> page editing -> ``export_album``.
    * **Auto-Pilot** — :meth:`Pipeline.run_autopilot` chains scan, curation,
      album generation and export in one call.

Consistency rules enforced here:
    * ``curate`` always runs in the order *rescore -> burst culling -> event
      clustering -> album sync*, which makes it idempotent.
    * A photo that stops being a keeper is removed from the album; emptied
      pages are dropped and affected templates recalculated.
    * After the organizer moves files (or an undo moves them back) and after
      the EXIF writer changes a file, the cached path / fingerprint is
      updated so the next scan does not re-analyze anything.
    * Every mutating method saves the state, once, when it is done.
    * Every mutating method first looks whether another window saved the same
      folder in the meantime, and continues from what that window saved.
    * Keep/reject decisions and page edits can be undone step by step
      (:meth:`Pipeline.undo_edit`) until the folder is scanned again.
"""

from __future__ import annotations

import dataclasses
import functools
import os
import tempfile
import time
from collections import Counter, deque
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from photoseder.domain.enums import (
    FileActionMode,
    LayoutTemplate,
    MetadataTarget,
    OrganizationStrategy,
    Orientation,
    RejectionCategory,
    SceneType,
)
from photoseder.domain.models import (
    ANALYSIS_VERSION,
    AlbumPage,
    AnalysisConfig,
    EventCluster,
    FileTransaction,
    OperationBatch,
    OrganizeOptions,
    PhotoItem,
    ProjectState,
    focal_point,
    new_id,
)
from photoseder.services.album_planner import (
    AlbumFit,
    AlbumGoal,
    assess,
    share_pages,
    spread_quota,
    suggest_additions,
    suggest_removals,
)
from photoseder.services.analyzer import OpenCvImageAnalyzer
from photoseder.services.browser import html_to_pdf, is_own_pdf
from photoseder.services.decision_sync import nearest_parent_state, pull_decisions
from photoseder.services.deduplicator import BURST_REJECTION_REASON, BurstDeduplicator
from photoseder.services.exporter import GENERATOR_TAG, HtmlAlbumExporter
from photoseder.services.interfaces import (
    Analyzer,
    Deduplicator,
    Exporter,
    ExportOptions,
    LayoutPlanner,
    MetadataStatus,
    MetadataWriter,
    Organizer,
    PrintQuality,
    ProgressCallback,
    StateStore,
)
from photoseder.services.layout_planner import MAX_PHOTOS_PER_PAGE, SmartLayoutPlanner
from photoseder.services.metadata_writer import ExifMetadataWriter
from photoseder.services.organizer import FolderOrganizer
from photoseder.services.state_manager import JsonStateStore
from photoseder.services.xmp_writer import XmpSidecarWriter

DEFAULT_ALBUM_FILENAME = "PhotoSeder_Album.html"
DEFAULT_PORTABLE_FOLDER = "PhotoSeder_Album_Portable"
PAGE_FOLDERS_DIR = "Album_Pages"
MANUAL_REJECTION_REASON = "Rejected manually"
FIT_REJECTION_REASON = "Dropped to reach the album size"
MAX_UNDO_STEPS = 50

#: What :meth:`Pipeline.undo_edit` restores for one photo.
_DECISION_FIELDS = (
    "is_selected",
    "rejection_category",
    "rejection_reason",
    "scene",
    "star_rating",
    "scene_locked",
    "rating_locked",
    "selection_locked",
    "fitted",
    "focal_x",
    "focal_y",
    "focal_locked",
    "caption",
)


@dataclass(slots=True)
class _Snapshot:
    """The user's decisions and the album pages at one moment."""

    photos: dict[str, tuple[object, ...]]
    pages: list[dict[str, object]]
    cover_photo_id: str


def _edit(*, undoable: bool = True) -> Callable:
    """Mark a pipeline method that changes the state.

    The outermost such call picks up what another window saved, remembers the
    previous decisions for undo, and writes the state file once at the end, no
    matter how many other marked methods it calls.
    """

    def decorate(method: Callable) -> Callable:
        @functools.wraps(method)
        def wrapper(self: Pipeline, *args: object, **kwargs: object) -> object:
            if self._edit_depth:
                return method(self, *args, **kwargs)
            self.refresh()
            before = self._snapshot() if undoable else None
            self._edit_depth += 1
            try:
                return method(self, *args, **kwargs)
            finally:
                self._edit_depth -= 1
                if before is not None and before != self._snapshot():
                    self._history.append(before)
                if self._unsaved:
                    self.save()

        return wrapper

    return decorate


@dataclass(slots=True)
class ScanReport:
    """Outcome of one scan.

    Attributes:
        analyzed: Files that were (re)analyzed in this scan.
        cached: Files served from the cache without touching pixels.
        moved: Files re-linked after being moved outside PhotoSeder.
        removed: Cached photos whose file disappeared.
        errors: ``rel_path -> reason`` for files that could not be decoded.
        rescored: Photos whose scores and decisions were recomputed from the
            cached measurements (no pixels read).
        reanalyzed_all: Every image was read again (the cached measurements were
            from an older analyzer, or a scan from scratch was asked for).
        forced: The user asked for a scan from scratch.
        synced: Photos whose decision was taken over from the main folder or from
            a day folder, where it was made later.
        config_changed: The thresholds differed from the ones the saved
            decisions were computed with, so they were re-evaluated.
    """

    analyzed: int = 0
    cached: int = 0
    moved: int = 0
    removed: int = 0
    errors: dict[str, str] = field(default_factory=dict)
    rescored: int = 0
    reanalyzed_all: bool = False
    forced: bool = False
    config_changed: bool = False
    synced: int = 0

    @property
    def full_scan(self) -> bool:
        """Whether images were read at all (False: a fast re-score from cache)."""
        return self.analyzed > 0


@dataclass(slots=True)
class RescoreReport:
    """Outcome of applying new thresholds.

    Attributes:
        changed: The thresholds really differed (False: nothing was touched).
        rescored: Photos recomputed from their cached measurements.
        newly_rejected: Photos that were kept before and rejected now.
        newly_kept: Photos that were rejected before and kept now.
    """

    changed: bool = False
    rescored: int = 0
    newly_rejected: int = 0
    newly_kept: int = 0


@dataclass(slots=True)
class MetadataReport:
    """Outcome of writing ratings and keywords for the whole project.

    Attributes:
        written: Files whose EXIF was rewritten.
        skipped: Files EXIF cannot be written to (not JPEG).
        failed: Files (or sidecars) that could not be written.
        sidecars: ``.xmp`` sidecar files written or updated.
        failures: ``rel_path -> reason`` for every failure.
    """

    written: int = 0
    skipped: int = 0
    failed: int = 0
    sidecars: int = 0
    failures: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class DashboardStats:
    """Numbers shown on the curation dashboard."""

    total: int = 0
    keepers: int = 0
    rejected_quality: int = 0
    rejected_duplicates: int = 0
    rejected_manual: int = 0
    heroes: int = 0
    scenes: dict[SceneType, int] = field(default_factory=dict)
    orientations: dict[Orientation, int] = field(default_factory=dict)
    stars: dict[int, int] = field(default_factory=dict)
    print_sizes: dict[str, int] = field(default_factory=dict)
    average_score: float = 0.0


class GroupBy(StrEnum):
    """What the album size is split by."""

    DAY = "day"
    EVENT = "event"


@dataclass(frozen=True, slots=True)
class UnitInfo:
    """One day or one event of the library.

    Attributes:
        key: ``YYYY-MM-DD`` for a day, the cluster id for an event.
        title: ``YYYY-MM-DD`` for a day, the event title for an event.
        kept: Photos of the unit that are kept now.
        available: Photos the unit could offer (kept ones plus restorable ones).
    """

    key: str
    title: str
    kept: int
    available: int


class Pipeline:
    """Coordinates analysis, curation, organization and album building."""

    def __init__(
        self,
        root: Path,
        *,
        analyzer: Analyzer | None = None,
        deduplicator: Deduplicator | None = None,
        organizer: Organizer | None = None,
        metadata_writer: MetadataWriter | None = None,
        sidecar_writer: MetadataWriter | None = None,
        layout_planner: LayoutPlanner | None = None,
        exporter: Exporter | None = None,
        state_store: StateStore | None = None,
        max_workers: int | None = None,
    ) -> None:
        """Open a project folder, loading its cached state if present.

        Args:
            root: Folder containing the photos.
            analyzer: Image analyzer (default: OpenCV + Haar cascades).
            deduplicator: Burst and event detector (default: dHash).
            organizer: File organizer (default: journaled folder organizer).
            metadata_writer: EXIF writer (default: piexif).
            sidecar_writer: XMP sidecar writer (default: ``.xmp`` next to the image).
            layout_planner: Page layout engine.
            exporter: Album renderer (default: HTML / CSS Grid).
            state_store: State persistence (default: JSON in the folder).
            max_workers: Analysis threads; defaults to the CPU count (max 8).

        Raises:
            NotADirectoryError: If ``root`` is not an existing directory.
        """
        root = root.expanduser().resolve()
        if not root.is_dir():
            raise NotADirectoryError(f"Not a folder: {root}")
        self._root = root
        self._analyzer: Analyzer = analyzer or OpenCvImageAnalyzer()
        self._deduplicator: Deduplicator = deduplicator or BurstDeduplicator()
        self._organizer: Organizer = organizer or FolderOrganizer(root)
        self._metadata_writer: MetadataWriter = metadata_writer or ExifMetadataWriter()
        self._sidecar_writer: MetadataWriter = sidecar_writer or XmpSidecarWriter()
        self._layout_planner: LayoutPlanner = layout_planner or SmartLayoutPlanner()
        self._exporter: Exporter = exporter or HtmlAlbumExporter()
        self._state_store: StateStore = state_store or JsonStateStore()
        self._max_workers = max_workers or min(8, os.cpu_count() or 2)
        self.save_error = ""
        self._edit_depth = 0
        self._unsaved = False
        self._history: deque[_Snapshot] = deque(maxlen=MAX_UNDO_STEPS)
        self._disk_signature = self._read_signature()
        self._state = self._state_store.load(root) or self._new_state()

    # ------------------------------------------------------------ accessors

    @property
    def root(self) -> Path:
        """Absolute project folder."""
        return self._root

    @property
    def state(self) -> ProjectState:
        """The live project state (mutate it only through pipeline methods)."""
        return self._state

    @property
    def has_cached_state(self) -> bool:
        """``True`` when the folder already has analyzed photos."""
        return bool(self._state.photos)

    def save(self) -> None:
        """Persist the current state (at the end of the running edit, if any).

        A failure (full disk, read-only folder) does not raise: it is kept in
        :attr:`save_error`.
        """
        self._unsaved = True
        if self._edit_depth:
            return
        try:
            self._state_store.save(self._state)
        except OSError as exc:
            # The decisions stay in memory and the next change saves them; the
            # screen shows ``save_error`` until then.
            self.save_error = str(exc)
            return
        self.save_error = ""
        self._unsaved = False
        self._disk_signature = self._read_signature()

    def refresh(self) -> bool:
        """Load the state again if another window saved this folder.

        Returns:
            ``True`` when a newer state was loaded.
        """
        signature = self._read_signature()
        if signature is None or signature == self._disk_signature:
            return False
        loaded = self._state_store.load(self._root)
        self._disk_signature = self._read_signature()
        if loaded is None:
            return False
        self._state = loaded
        self._history.clear()
        return True

    def _read_signature(self) -> object:
        """Identity of the saved state on disk (``None`` if the store has none)."""
        read = getattr(self._state_store, "signature", None)
        return read(self._root) if read is not None else None

    def _new_state(self) -> ProjectState:
        """Empty state; a day folder starts with the settings of its main folder."""
        state = ProjectState(root=self._root)
        parent = nearest_parent_state(self._root)
        if parent is not None:
            state.config = dataclasses.replace(parent.config)
        return state

    # ---------------------------------------------------------- undo of edits

    def _snapshot(self) -> _Snapshot:
        """Copy everything :meth:`undo_edit` can bring back."""
        return _Snapshot(
            photos={
                pid: tuple(getattr(photo, name) for name in _DECISION_FIELDS)
                for pid, photo in self._state.photos.items()
            },
            pages=[page.to_dict() for page in self._state.pages],
            cover_photo_id=self._state.cover_photo_id,
        )

    def can_undo_edit(self) -> bool:
        """``True`` when a decision or a page edit can be undone."""
        return bool(self._history)

    @_edit(undoable=False)
    def undo_edit(self) -> bool:
        """Undo the last keep/reject decision or album edit.

        Returns:
            ``False`` when there was nothing to undo.
        """
        if not self._history:
            return False
        previous = self._history.pop()
        for pid, values in previous.photos.items():
            photo = self._state.photos.get(pid)
            if photo is None or values == tuple(getattr(photo, n) for n in _DECISION_FIELDS):
                continue
            for name, value in zip(_DECISION_FIELDS, values, strict=True):
                setattr(photo, name, value)
            photo.decided_at = time.time()
        self._state.pages = [AlbumPage.from_dict(page) for page in previous.pages]
        self._state.cover_photo_id = previous.cover_photo_id
        self.curate()
        return True

    # ----------------------------------------------------- scan and curate

    @_edit(undoable=False)
    def scan_and_analyze(
        self, progress: ProgressCallback | None = None, *, from_scratch: bool = False
    ) -> ScanReport:
        """Synchronize the state with the folder and analyze what changed.

        Only new or modified files are decoded; everything else comes from
        the cache. Analysis runs on a thread pool — OpenCV releases the GIL
        during decoding, filtering and cascade detection, so threads scale
        without the pickling and start-up cost of processes.

        Args:
            progress: Optional ``(done, total, rel_path)`` reporter.
            from_scratch: Read every image again instead of trusting the cache.
                Manual decisions (kept, rejected, type, stars) are carried over.

        Returns:
            Counts of analyzed, cached, moved and removed files plus errors.
        """
        self._repath_interrupted()
        self._history.clear()
        state = self._state
        discovered = self._state_store.discover(self._root, self._organizer.linked_copies())
        diff = self._state_store.diff(state, discovered)
        report = ScanReport(cached=diff.unchanged, moved=len(diff.moved), removed=len(diff.removed))
        detector = self.face_detector_name
        previous_detector = state.face_detector or "Haar"  # older states used Haar
        detector_changed = (
            bool(state.photos) and detector != "unknown" and (detector != previous_detector)
        )
        report.forced = from_scratch
        if from_scratch or state.analysis_version != ANALYSIS_VERSION or detector_changed:
            # Measurements taken by an older analyzer, or by another face
            # detector, cannot be mixed with new ones: read every image again
            # (manual decisions are carried over below).
            diff.modified = sorted({*diff.modified, *state.photos_by_path()} & set(discovered))
            report.cached = 0
            report.reanalyzed_all = True
            state.analysis_version = ANALYSIS_VERSION
        if detector != "unknown":
            state.face_detector = detector

        for photo_id in diff.removed:
            state.photos.pop(photo_id, None)
        for photo_id, rel_path in diff.moved.items():
            state.photos[photo_id].rel_path = rel_path

        by_path = state.photos_by_path()
        pending = [*diff.new, *diff.modified]
        state.unreadable = {
            path: reason
            for path, reason in state.unreadable.items()
            if path in discovered and path not in pending
        }

        total = len(pending)
        if total:
            with ThreadPoolExecutor(max_workers=self._max_workers) as pool:
                futures = {
                    pool.submit(self._analyzer.analyze, self._root, rel_path): rel_path
                    for rel_path in pending
                }
                for done, future in enumerate(as_completed(futures), start=1):
                    rel_path = futures[future]
                    previous = by_path.get(rel_path)
                    try:
                        photo = future.result()
                    except Exception as exc:  # one bad file must never stop the scan
                        report.errors[rel_path] = str(exc) or type(exc).__name__
                        if previous is not None:
                            state.photos.pop(previous.photo_id, None)
                    else:
                        if previous is not None:
                            self._inherit_identity(photo, previous)
                        state.photos[photo.photo_id] = photo
                        report.analyzed += 1
                    if progress is not None:
                        progress(done, total, rel_path)

        state.unreadable.update(report.errors)
        report.config_changed = bool(state.config_hash) and (
            state.config_hash != state.config.fingerprint()
        )
        report.synced = pull_decisions(state)
        report.rescored = self.curate()
        return report

    def _repath_interrupted(self) -> None:
        """Follow files that were moved just before a crash cut a batch short."""
        recover = getattr(self._organizer, "recover_interrupted", None)
        batch = (recover() if recover is not None else None) or self._organizer.last_batch()
        for transaction in batch.transactions if batch is not None else ():
            photo = self._state.photos.get(transaction.photo_id)
            if (
                photo is not None
                and transaction.executed
                and transaction.mode is FileActionMode.MOVE
                and photo.absolute_path(self._root) == Path(transaction.source)
                and not os.path.lexists(transaction.source)
                and os.path.lexists(transaction.destination)
            ):
                self._repath(transaction.photo_id, Path(transaction.destination))

    @staticmethod
    def _inherit_identity(photo: PhotoItem, previous: PhotoItem) -> None:
        """Carry the id and manual decisions of a re-analyzed photo over."""
        photo.photo_id = previous.photo_id
        photo.caption, photo.decided_at = previous.caption, previous.decided_at
        if previous.focal_locked:
            photo.focal_x, photo.focal_y = previous.focal_x, previous.focal_y
            photo.focal_locked = True
        if previous.scene_locked:
            photo.scene, photo.scene_locked = previous.scene, True
        if previous.rating_locked:
            photo.star_rating, photo.rating_locked = previous.star_rating, True
        if previous.selection_locked:
            photo.selection_locked = True
            photo.fitted = previous.fitted
            photo.is_selected = previous.is_selected
            photo.rejection_category = previous.rejection_category
            photo.rejection_reason = previous.rejection_reason

    @_edit(undoable=False)
    def curate(self) -> int:
        """Re-apply all automatic decisions and save.

        Order matters: scores first (resets automatic rejections), then burst
        culling (needs fresh scores), then event clustering, then the album
        is reconciled with the new keeper set. Only cached measurements are
        used; manual decisions are left alone (see ``Analyzer.rescore``).

        Returns:
            Number of photos that were re-evaluated.
        """
        state = self._state
        photos = list(state.photos.values())
        for photo in photos:
            self._analyzer.rescore(photo, state.config)
        self._deduplicator.mark_bursts(photos, state.config)
        state.clusters = self._deduplicator.cluster_events(photos, state.config)
        state.config_hash = state.config.fingerprint()
        self._sync_album()
        self.save()
        return len(photos)

    @property
    def face_detector_name(self) -> str:
        """Which face detector measures the photos (``unknown`` for a custom analyzer)."""
        return str(getattr(self._analyzer, "face_detector_name", "unknown"))

    @property
    def config_is_current(self) -> bool:
        """Whether the saved decisions were computed with the current thresholds."""
        return self._state.config_hash == self._state.config.fingerprint()

    @_edit(undoable=False)
    def update_config(self, config: AnalysisConfig) -> RescoreReport:
        """Apply new thresholds; no image is re-read.

        Does nothing when the thresholds are the ones the decisions already
        reflect, so calling it on every UI run is cheap.

        Args:
            config: The thresholds to use from now on.

        Returns:
            What changed. ``changed`` is False when nothing had to be redone.
        """
        state = self._state
        if state.config_hash == config.fingerprint():
            state.config = config
            return RescoreReport()
        before = {pid: p.is_selected for pid, p in state.photos.items()}
        state.config = config
        rescored = self.curate()
        report = RescoreReport(changed=True, rescored=rescored)
        for pid, photo in state.photos.items():
            was_kept = before.get(pid, photo.is_selected)
            if was_kept and not photo.is_selected:
                report.newly_rejected += 1
            elif not was_kept and photo.is_selected:
                report.newly_kept += 1
        return report

    def stats(self) -> DashboardStats:
        """Compute the dashboard numbers from the current state."""
        photos = list(self._state.photos.values())
        categories = Counter(p.rejection_category for p in photos if not p.is_selected)
        keepers = [p for p in photos if p.is_selected]
        scenes = Counter(p.scene for p in keepers)
        return DashboardStats(
            total=len(photos),
            keepers=len(keepers),
            rejected_quality=categories[RejectionCategory.QUALITY],
            rejected_duplicates=categories[RejectionCategory.DUPLICATE],
            rejected_manual=categories[RejectionCategory.MANUAL],
            heroes=sum(1 for p in keepers if p.star_rating == 5),
            scenes={scene: scenes.get(scene, 0) for scene in SceneType},
            orientations={o: sum(1 for p in keepers if p.orientation is o) for o in Orientation},
            stars={n: sum(1 for p in keepers if p.star_rating == n) for n in range(5, 0, -1)},
            print_sizes=dict(Counter(p.print_size.name if p.print_size else "-" for p in keepers)),
            average_score=(
                sum(p.metrics.overall_score for p in keepers) / len(keepers) if keepers else 0.0
            ),
        )

    # ------------------------------------------------------ manual curation

    @_edit()
    def set_selected(self, photo_id: str, selected: bool) -> None:
        """Restore a photo to the keepers or reject it manually."""
        self._choose(photo_id, selected, fitted=False)
        self._sync_album()
        self.save()

    def _choose(self, photo_id: str, selected: bool, *, fitted: bool) -> None:
        """Fix keep/reject, for this very photo or (``fitted``) to reach the album size."""
        photo = self._state.photos[photo_id]
        photo.fitted = fitted
        photo.is_selected = selected
        photo.selection_locked = True
        photo.decided_at = time.time()
        if selected:
            photo.rejection_category = RejectionCategory.NONE
            photo.rejection_reason = None
        else:
            photo.rejection_category = RejectionCategory.MANUAL
            photo.rejection_reason = FIT_REJECTION_REASON if fitted else MANUAL_REJECTION_REASON

    def burst_winner(self, photo_id: str) -> PhotoItem | None:
        """The photo kept from the burst ``photo_id`` belongs to, if it is another photo.

        Returns:
            The best kept photo of the same burst, or ``None`` when the photo is
            in no burst or nothing else from the burst is kept.
        """
        photo = self._state.photos[photo_id]
        if photo.burst_id is None:
            return None
        kept = [
            other
            for other in self._state.photos.values()
            if other.burst_id == photo.burst_id and other.is_selected and other is not photo
        ]
        return max(kept, key=lambda p: p.metrics.overall_score, default=None)

    @_edit()
    def swap_burst_winner(self, photo_id: str) -> PhotoItem:
        """Keep ``photo_id`` instead of the photo that won its burst.

        Both decisions are manual, so later scans and setting changes leave them
        alone.

        Args:
            photo_id: A rejected photo of a burst.

        Returns:
            The photo that was kept before and is rejected now.

        Raises:
            ValueError: The photo is kept already, is in no burst, or no other
                photo of its burst is kept.
        """
        photo = self._state.photos[photo_id]
        winner = self.burst_winner(photo_id)
        if photo.is_selected or winner is None:
            raise ValueError("There is no kept photo in this burst to swap with")
        photo.fitted = winner.fitted = False
        photo.is_selected = True
        photo.selection_locked = True
        photo.rejection_category = RejectionCategory.NONE
        photo.rejection_reason = None
        winner.is_selected = False
        winner.selection_locked = True
        winner.rejection_category = RejectionCategory.DUPLICATE
        winner.rejection_reason = BURST_REJECTION_REASON
        photo.decided_at = winner.decided_at = time.time()
        self._sync_album()
        self.save()
        return winner

    @_edit()
    def set_scene(self, photo_id: str, scene: SceneType) -> None:
        """Override a photo's scene type."""
        photo = self._state.photos[photo_id]
        photo.scene = scene
        photo.scene_locked = True
        photo.decided_at = time.time()
        self.save()

    @_edit()
    def set_rating(self, photo_id: str, stars: int) -> None:
        """Override a photo's star rating (clamped to 1-5)."""
        photo = self._state.photos[photo_id]
        photo.star_rating = min(max(int(stars), 1), 5)
        photo.rating_locked = True
        photo.decided_at = time.time()
        self.save()

    @_edit()
    def reset_overrides(self, photo_id: str) -> None:
        """Drop all manual decisions for a photo and re-curate."""
        photo = self._state.photos[photo_id]
        photo.scene_locked = photo.rating_locked = photo.selection_locked = False
        photo.fitted = False
        photo.decided_at = time.time()
        self.curate()

    # ---------------------------------------------------------- organization

    def page_folder_options(self, options: OrganizeOptions | None = None) -> OrganizeOptions:
        """Options for the ``BY_PAGE`` strategy, filled in from the album.

        Every photo on an album page gets ``Album_Pages/Page_NN`` as its folder
        and its position on that page (for the ``NN_`` file-name prefix).
        """
        base = options or OrganizeOptions()
        pages = self._state.pages
        width = max(2, len(str(len(pages))))
        folders: dict[str, str] = {}
        positions: dict[str, int] = {}
        for number, page in enumerate(pages, start=1):
            for position, photo_id in enumerate(page.photo_ids, start=1):
                folders[photo_id] = f"{PAGE_FOLDERS_DIR}/Page_{number:0{width}d}"
                positions[photo_id] = position
        return dataclasses.replace(base, page_folders=folders, page_positions=positions)

    def _organize_options(
        self, strategy: OrganizationStrategy, options: OrganizeOptions | None
    ) -> OrganizeOptions | None:
        """Add the album's page folders when the strategy needs them."""
        if strategy is OrganizationStrategy.BY_PAGE:
            return self.page_folder_options(options)
        return options

    def preview_organization(
        self,
        strategy: OrganizationStrategy,
        mode: FileActionMode,
        options: OrganizeOptions | None = None,
    ) -> list[FileTransaction]:
        """Dry run: the exact operations a strategy would perform."""
        batch = self._organizer.organize(
            list(self._state.photos.values()),
            self._state.clusters,
            strategy,
            mode,
            self._organize_options(strategy, options),
            dry_run=True,
        )
        return batch.transactions

    def skipped_by_limit(self, strategy: OrganizationStrategy, options: OrganizeOptions) -> int:
        """Photos that ``max_per_folder`` would leave out of a strategy."""
        return self._organizer.skipped_by_limit(
            list(self._state.photos.values()),
            self._state.clusters,
            strategy,
            self._organize_options(strategy, options) or options,
        )

    @_edit(undoable=False)
    def execute_organization(
        self,
        strategy: OrganizationStrategy,
        mode: FileActionMode,
        options: OrganizeOptions | None = None,
        progress: ProgressCallback | None = None,
        stop: Callable[[], bool] | None = None,
    ) -> OperationBatch:
        """Execute a strategy and track moved files in the state.

        ``progress`` hears about every file, and ``stop`` is asked before each
        one; what was not reached can be finished later (:meth:`resume_files`).
        """
        batch = self._organizer.organize(
            list(self._state.photos.values()),
            self._state.clusters,
            strategy,
            mode,
            self._organize_options(strategy, options),
            progress=progress,
            stop=stop,
        )
        self._follow(batch)
        self.save()
        return batch

    def _follow(self, batch: OperationBatch) -> None:
        """Point the photos at where a batch moved them."""
        for transaction in batch.transactions:
            if transaction.executed and transaction.mode is FileActionMode.MOVE:
                self._repath(transaction.photo_id, Path(transaction.destination))

    def unfinished_files(self) -> tuple[OperationBatch, int] | None:
        """The last file action, if it was cut short, and how many files are left."""
        batch = self._organizer.unfinished()
        return None if batch is None else (batch, len(self._organizer.pending(batch)))

    @_edit(undoable=False)
    def resume_files(
        self, progress: ProgressCallback | None = None, stop: Callable[[], bool] | None = None
    ) -> OperationBatch | None:
        """Finish a file action that was cut short."""
        batch = self._organizer.resume(progress, stop)
        if batch is not None:
            self._follow(batch)
            self.save()
        return batch

    def settle_files(self) -> None:
        """Leave a file action that was cut short as it is."""
        self._organizer.settle()

    def last_file_action(self) -> OperationBatch | None:
        """The file action that undo would take back."""
        return self._organizer.last_batch()

    def numbered_names(
        self, prefix: str, *, only_kept: bool = True, start: int = 1
    ) -> dict[str, str]:
        """New names ``prefix_001``, ``prefix_002``... in time order (``photo_id -> name``)."""
        chosen = sorted(
            (p for p in self._state.photos.values() if p.is_selected or not only_kept),
            key=lambda p: (p.captured_at, p.rel_path),
        )
        width = max(3, len(str(start + len(chosen))))
        stem = prefix.strip() or "Photo"
        return {p.photo_id: f"{stem}_{start + i:0{width}d}" for i, p in enumerate(chosen)}

    def preview_rename(self, names: dict[str, str]) -> list[FileTransaction]:
        """Dry run of renaming photos to exactly the given names."""
        return self.preview_organization(
            OrganizationStrategy.RENAME_BY_DATE,
            FileActionMode.MOVE,
            OrganizeOptions(custom_names=names),
        )

    def rename_photos(
        self, names: dict[str, str], progress: ProgressCallback | None = None
    ) -> OperationBatch:
        """Rename photos to exactly the given names. It is journaled, so it can be undone."""
        return self.execute_organization(
            OrganizationStrategy.RENAME_BY_DATE,
            FileActionMode.MOVE,
            OrganizeOptions(custom_names=names),
            progress,
        )

    def can_undo_organization(self) -> bool:
        """``True`` when there is an organization batch to undo."""
        return self._organizer.can_undo()

    @_edit(undoable=False)
    def undo_last_organization(
        self, progress: ProgressCallback | None = None
    ) -> OperationBatch | None:
        """Undo the most recent organization batch and restore paths."""
        batch = self._organizer.undo_last_operation(progress)
        if batch is None:
            return None
        for transaction in reversed(batch.transactions):
            reverted = not transaction.executed and transaction.note == "Reverted"
            if reverted and transaction.mode is FileActionMode.MOVE:
                self._repath(transaction.photo_id, Path(transaction.source))
        self.save()
        return batch

    def _repath(self, photo_id: str, absolute: Path) -> None:
        """Point a photo at its new location on disk."""
        photo = self._state.photos.get(photo_id)
        if photo is None:
            return
        try:
            photo.rel_path = absolute.relative_to(self._root).as_posix()
        except ValueError:
            return

    # -------------------------------------------------------------- metadata

    @_edit(undoable=False)
    def write_metadata(
        self,
        progress: ProgressCallback | None = None,
        target: MetadataTarget = MetadataTarget.EXIF,
    ) -> MetadataReport:
        """Write ratings and keywords for every analyzed photo.

        The file fingerprint in the state is refreshed after each EXIF write so
        the tagged file is not treated as modified by the next scan. ``.xmp``
        sidecars never touch the image, so its fingerprint (and any hard link
        to it) stays as it was.

        Args:
            progress: Optional ``(done, total, rel_path)`` reporter.
            target: EXIF inside JPEGs, XMP sidecar files, or both.

        Returns:
            Counts of written, skipped (non-JPEG), sidecar and failed files.
        """
        report = MetadataReport()
        titles = {c.cluster_id: c.title for c in self._state.clusters}
        photos = self._state.chronological()
        for done, photo in enumerate(photos, start=1):
            path = photo.absolute_path(self._root)
            title = titles.get(photo.cluster_id or "")
            if target in (MetadataTarget.EXIF, MetadataTarget.BOTH):
                result = self._metadata_writer.write(path, photo, title)
                match result.status:
                    case MetadataStatus.WRITTEN:
                        report.written += 1
                        stat = path.stat()
                        photo.size_bytes, photo.mtime_ns = stat.st_size, stat.st_mtime_ns
                    case MetadataStatus.SKIPPED:
                        report.skipped += 1
                    case MetadataStatus.FAILED:
                        report.failed += 1
                        report.failures[photo.rel_path] = result.message
            if target in (MetadataTarget.XMP, MetadataTarget.BOTH):
                sidecar = self._sidecar_writer.write(path, photo, title)
                if sidecar.status is MetadataStatus.WRITTEN:
                    report.sidecars += 1
                else:
                    report.failed += 1
                    report.failures[photo.rel_path] = sidecar.message
            if progress is not None:
                progress(done, len(photos), photo.rel_path)
        self.save()
        return report

    # ----------------------------------------------------------------- album

    def keepers(self, cluster_id: str | None = None) -> list[PhotoItem]:
        """Selected photos in chronological order, optionally for one event."""
        return [
            photo
            for photo in self._state.chronological()
            if photo.is_selected and (cluster_id is None or photo.cluster_id == cluster_id)
        ]

    @_edit()
    def generate_album(
        self,
        max_photos_per_page: int = 4,
        chapter_breaks: bool = True,
        page_count: int | None = None,
    ) -> list[AlbumPage]:
        """Build the whole album in one step, replacing existing pages.

        Args:
            max_photos_per_page: Upper bound per page (1-12).
            chapter_breaks: Start every event on a new page with a heading.
                When ``False`` all keepers flow as one continuous sequence.
            page_count: Make this many pages, whatever ``max_photos_per_page`` says.
                There are more only when there are more events than pages.

        Returns:
            The new pages.
        """
        pages: list[AlbumPage] = []
        shares = self._page_shares(page_count) if page_count and chapter_breaks else {}
        if chapter_breaks:
            for cluster in self._state.clusters:
                pages.extend(
                    self._plan(
                        self.keepers(cluster.cluster_id),
                        cluster,
                        max_photos_per_page,
                        shares.get(cluster.cluster_id),
                    )
                )
        else:
            pages = self._plan(self.keepers(), None, max_photos_per_page, page_count)
        self._state.pages = pages
        self.save()
        return pages

    @_edit()
    def generate_chapter(
        self,
        cluster_id: str,
        max_photos_per_page: int = 4,
        page_count: int | None = None,
    ) -> list[AlbumPage]:
        """Build (or rebuild) the pages of one event, keeping the others.

        The chapter's pages are inserted at the chronologically correct
        position among the chapters that already exist.

        Args:
            cluster_id: Event to lay out.
            max_photos_per_page: Upper bound per page (1-12).
            page_count: Pages of the *whole album*; the event gets its share of them.

        Returns:
            The chapter's new pages.

        Raises:
            KeyError: If the event does not exist.
        """
        cluster = self._state.cluster_by_id(cluster_id)
        if cluster is None:
            raise KeyError(f"Unknown event: {cluster_id}")
        share = self._page_shares(page_count).get(cluster_id) if page_count else None
        new_pages = self._plan(self.keepers(cluster_id), cluster, max_photos_per_page, share)

        order = {c.cluster_id: i for i, c in enumerate(self._state.clusters)}
        position = order[cluster_id]
        kept = [p for p in self._state.pages if p.cluster_id != cluster_id]
        # A photo placed manually on another chapter's page moves back home.
        placed = {pid for page in new_pages for pid in page.photo_ids}
        for page in kept:
            page.photo_ids = [pid for pid in page.photo_ids if pid not in placed]
        insert_at = len(kept)
        for index, page in enumerate(kept):
            if order.get(page.cluster_id or "", -1) > position:
                insert_at = index
                break
        self._state.pages = [*kept[:insert_at], *new_pages, *kept[insert_at:]]
        self._sync_album()
        self.save()
        return new_pages

    def _page_shares(self, page_count: int) -> dict[str, int]:
        """How many of the album's pages each event gets, ``cluster_id -> pages``."""
        counts = Counter(p.cluster_id for p in self._state.photos.values() if p.is_selected)
        ordered = {c.cluster_id: counts[c.cluster_id] for c in self._state.clusters}
        return share_pages(ordered, page_count, MAX_PHOTOS_PER_PAGE)

    def chapters_built(self) -> set[str]:
        """Ids of the events that currently have album pages."""
        return {page.cluster_id for page in self._state.pages if page.cluster_id}

    # ------------------------------------------------------------ album goal

    @property
    def album_title(self) -> str:
        """The album's name (empty if not set)."""
        return self._state.album_title

    @_edit(undoable=False)
    def set_album_title(self, title: str) -> None:
        """Name the album; the name is used for the cover and the file names."""
        self._state.album_title = title.strip()
        self.save()

    @property
    def album_goal(self) -> AlbumGoal | None:
        """The page and photo count the user is aiming for, if set."""
        return AlbumGoal.from_dict(self._state.album_goal) if self._state.album_goal else None

    @_edit(undoable=False)
    def set_album_goal(self, pages: int, photos_per_page: int) -> AlbumGoal:
        """Set how many pages and how many photos per page the album should have.

        Raises:
            ValueError: If either number is out of range.
        """
        goal = AlbumGoal(pages, photos_per_page)
        self._state.album_goal = goal.to_dict()
        self.save()
        return goal

    @_edit(undoable=False)
    def clear_album_goal(self) -> None:
        """Forget the album goal."""
        self._state.album_goal = {}
        self.save()

    def estimated_pages(self, photos_per_page: int, chapter_breaks: bool = True) -> int:
        """How many pages the current keepers would fill (nothing is changed)."""
        if not chapter_breaks:
            return len(self._plan(self.keepers(), None, photos_per_page))
        return sum(self.pages_per_event(photos_per_page).values())

    def pages_per_event(self, photos_per_page: int) -> dict[str, int]:
        """Pages each event's keepers would fill, ``cluster_id -> pages`` (nothing is changed)."""
        return {
            c.cluster_id: len(self._plan(self.keepers(c.cluster_id), c, photos_per_page))
            for c in self._state.clusters
        }

    def album_fit(self) -> AlbumFit | None:
        """Compare the keepers with the goal; ``None`` when no goal is set."""
        goal = self.album_goal
        if goal is None:
            return None
        return assess(len(self.keepers()), goal, self.estimated_pages(goal.photos_per_page))

    def fit_suggestions(self) -> tuple[list[PhotoItem], list[PhotoItem]]:
        """Photos to bring back and photos to drop to reach the goal.

        Returns:
            ``(additions, removals)``; at most one of them is non-empty.
        """
        goal = self.album_goal
        if goal is None:
            return [], []
        keepers = self.keepers()
        diff = len(keepers) - goal.target_photos
        if diff < 0:
            return suggest_additions(self._state.photos.values(), -diff), []
        return [], suggest_removals(keepers, diff)

    def unit_overview(self, by: GroupBy) -> list[UnitInfo]:
        """Kept and available photos per day or per event, in time order.

        An *event* is a part of a day (morning, afternoon...), see ``EventCluster``.
        """
        kept: dict[str, int] = {}
        available: dict[str, int] = {}
        for photo in self._state.photos.values():
            key = self._unit_key(photo, by)
            if photo.is_selected:
                kept[key] = kept.get(key, 0) + 1
            if photo.is_selected or (
                not photo.is_pinned and photo.rejection_category is not RejectionCategory.DUPLICATE
            ):
                available[key] = available.get(key, 0) + 1
        if by is GroupBy.DAY:
            order = sorted(available)
            titles = {key: key for key in order}
        else:
            order = [c.cluster_id for c in self._state.clusters if c.cluster_id in available]
            order += sorted(set(available) - set(order))
            titles = {
                key: (c.title if (c := self._state.cluster_by_id(key)) else key) for key in order
            }
        return [UnitInfo(key, titles[key], kept.get(key, 0), available[key]) for key in order]

    def photos_by_unit(self, by: GroupBy) -> dict[str, list[PhotoItem]]:
        """Photos that are kept or could be, per day or per event, in time order."""
        units: dict[str, list[PhotoItem]] = {}
        for photo in self._state.chronological():
            if photo.is_selected or photo.rejection_category is not RejectionCategory.DUPLICATE:
                units.setdefault(self._unit_key(photo, by), []).append(photo)
        return units

    @staticmethod
    def _unit_key(photo: PhotoItem, by: GroupBy) -> str:
        """The day (``YYYY-MM-DD``) or event id a photo belongs to."""
        if by is GroupBy.DAY:
            return photo.captured_at.date().isoformat()
        return photo.cluster_id or ""

    def suggested_quotas(self, by: GroupBy) -> dict[str, int]:
        """A proportional split of the album goal between days or events (empty without a goal)."""
        goal = self.album_goal
        if goal is None:
            return {}
        units = self.unit_overview(by)
        return spread_quota(
            {u.key: u.kept for u in units}, goal.target_photos, {u.key: u.available for u in units}
        )

    @_edit()
    def apply_quotas(self, quotas: dict[str, int], by: GroupBy) -> list[str]:
        """Make every day or event keep the given number of photos (best photos first).

        Photos pinned by hand are never dropped. Photos are added from the unit's
        own rejected photos (never duplicates or ones rejected by hand).

        Returns:
            Ids of the photos that were changed, for :meth:`release_selection`.
        """
        changed: list[str] = []
        for key, wanted in quotas.items():
            members = [p for p in self._state.photos.values() if self._unit_key(p, by) == key]
            kept = [p for p in members if p.is_selected]
            if len(kept) > wanted:
                picks = [(p, False) for p in suggest_removals(kept, len(kept) - wanted)]
            else:
                picks = [(p, True) for p in suggest_additions(members, wanted - len(kept))]
            for photo, keep in picks:
                self._choose(photo.photo_id, keep, fitted=True)
                changed.append(photo.photo_id)
        self._sync_album()
        self.save()
        return changed

    @_edit()
    def fit_to_goal(self) -> list[str]:
        """Apply :meth:`fit_suggestions`; a later change of the goal may turn them around.

        Returns:
            Ids of the photos that were changed, so the caller can offer an undo
            through :meth:`release_selection`.
        """
        additions, removals = self.fit_suggestions()
        changed = [(p, True) for p in additions] + [(p, False) for p in removals]
        for photo, keep in changed:
            self._choose(photo.photo_id, keep, fitted=True)
        self._sync_album()
        self.save()
        return [photo.photo_id for photo, _ in changed]

    @_edit()
    def release_selection(self, photo_ids: Sequence[str]) -> None:
        """Hand the keep/reject decision of these photos back to the automatic rules."""
        for photo_id in photo_ids:
            if photo_id in self._state.photos:
                self._state.photos[photo_id].selection_locked = False
                self._state.photos[photo_id].fitted = False
                self._state.photos[photo_id].decided_at = time.time()
        self.curate()

    @_edit()
    def clear_album(self) -> None:
        """Remove all album pages."""
        self._state.pages = []
        self.save()

    def _plan(
        self,
        photos: Sequence[PhotoItem],
        cluster: EventCluster | None,
        max_photos_per_page: int,
        page_count: int | None = None,
    ) -> list[AlbumPage]:
        """Delegate to the layout planner."""
        return self._layout_planner.plan_pages(
            photos,
            self._state.config,
            max_photos_per_page=max_photos_per_page,
            cluster=cluster,
            page_count=page_count,
        )

    def _sync_album(self) -> None:
        """Drop non-keepers from pages, remove empty pages, fix templates.

        A chapter heading on a page that gets removed is handed to the next
        page of the same chapter so the heading is not lost.
        """
        photos = self._state.photos
        synced: list[AlbumPage] = []
        orphan_heading: tuple[str | None, str] | None = None
        for page in self._state.pages:
            valid = [pid for pid in page.photo_ids if pid in photos and photos[pid].is_selected]
            changed = valid != page.photo_ids
            page.photo_ids = valid
            if not valid:
                if page.chapter_title:
                    orphan_heading = (page.cluster_id, page.chapter_title)
                continue
            if orphan_heading and orphan_heading[0] == page.cluster_id:
                page.chapter_title = page.chapter_title or orphan_heading[1]
            orphan_heading = None
            if changed:
                self._layout_planner.recalculate_page(page, photos)
            synced.append(page)
        self._state.pages = synced

    # ---------------------------------------------------------- page editing

    def page_index(self, page_id: str) -> int:
        """Position of a page in the album.

        Raises:
            KeyError: If the page does not exist.
        """
        for index, page in enumerate(self._state.pages):
            if page.page_id == page_id:
                return index
        raise KeyError(f"Unknown page: {page_id}")

    def _page(self, page_id: str) -> AlbumPage:
        """Look a page up by id."""
        return self._state.pages[self.page_index(page_id)]

    def unused_keepers(self) -> list[PhotoItem]:
        """Keepers that are not placed on any album page."""
        placed = {pid for page in self._state.pages for pid in page.photo_ids}
        return [photo for photo in self.keepers() if photo.photo_id not in placed]

    @_edit()
    def set_page_template(self, page_id: str, template: LayoutTemplate) -> None:
        """Switch a page's layout template.

        Raises:
            ValueError: If the template cannot hold the page's photos.
        """
        page = self._page(page_id)
        if template.capacity < len(page.photo_ids):
            raise ValueError(
                f"{template.label} holds {template.capacity} photo(s); "
                f"the page has {len(page.photo_ids)}"
            )
        page.template = template
        page.template_locked = True
        self.save()

    @_edit()
    def reset_page_template(self, page_id: str) -> None:
        """Return a page to automatic template selection."""
        page = self._page(page_id)
        page.template_locked = False
        self._layout_planner.recalculate_page(page, self._state.photos)
        self.save()

    @_edit()
    def reorder_photo(self, page_id: str, photo_id: str, offset: int) -> None:
        """Swap a photo with its neighbour ``offset`` slots away (-1 or +1)."""
        page = self._page(page_id)
        index = page.photo_ids.index(photo_id)
        target = index + offset
        if 0 <= target < len(page.photo_ids):
            page.photo_ids[index], page.photo_ids[target] = (
                page.photo_ids[target],
                page.photo_ids[index],
            )
            self.save()

    @_edit()
    def reorder_page(self, page_id: str, photo_ids: Sequence[str]) -> None:
        """Put the photos of a page in the given order.

        Raises:
            ValueError: ``photo_ids`` are not exactly the photos on the page.
        """
        page = self._page(page_id)
        if sorted(photo_ids) != sorted(page.photo_ids):
            raise ValueError("The new order must hold exactly the photos on the page")
        page.photo_ids = list(photo_ids)
        self.save()

    @_edit()
    def set_caption(self, photo_id: str, text: str) -> None:
        """Write the text printed with a photo in the album (empty removes it)."""
        photo = self._state.photos[photo_id]
        photo.caption = " ".join(text.split())
        photo.decided_at = time.time()
        self.save()

    @_edit()
    def set_focal_point(self, photo_id: str, x: float, y: float) -> None:
        """Choose the part of a photo that stays visible when it is cropped (percent)."""
        photo = self._state.photos[photo_id]
        photo.focal_x, photo.focal_y = min(max(x, 0.0), 100.0), min(max(y, 0.0), 100.0)
        photo.focal_locked = True
        photo.decided_at = time.time()
        self.save()

    @_edit()
    def reset_focal_point(self, photo_id: str) -> None:
        """Go back to the automatic focal point (the faces, or the middle)."""
        photo = self._state.photos[photo_id]
        photo.focal_x, photo.focal_y = focal_point(photo.metrics.faces)
        photo.focal_locked = False
        photo.decided_at = time.time()
        self.save()

    @_edit()
    def set_cover_photo(self, photo_id: str) -> None:
        """Choose the photo on the cover page (empty = text only)."""
        self._state.cover_photo_id = photo_id if photo_id in self._state.photos else ""
        self.save()

    @_edit()
    def add_photo_to_page(self, page_id: str, photo_id: str) -> None:
        """Place a keeper on a page (removing it from any other page).

        Raises:
            ValueError: If the page is full or the photo is not a keeper.
        """
        page = self._page(page_id)
        photo = self._state.photos[photo_id]
        if not photo.is_selected:
            raise ValueError("Only keepers can be placed in the album")
        if photo_id in page.photo_ids:
            return
        if len(page.photo_ids) >= MAX_PHOTOS_PER_PAGE:
            raise ValueError(f"A page holds at most {MAX_PHOTOS_PER_PAGE} photos")
        for other in self._state.pages:
            if photo_id in other.photo_ids:
                other.photo_ids.remove(photo_id)
                self._layout_planner.recalculate_page(other, self._state.photos)
        page.photo_ids.append(photo_id)
        self._layout_planner.recalculate_page(page, self._state.photos)
        self._sync_album()
        self.save()

    def move_photo(self, photo_id: str, target_page_id: str) -> None:
        """Move a photo from its current page to another page."""
        self.add_photo_to_page(target_page_id, photo_id)

    @_edit()
    def remove_photo_from_page(self, page_id: str, photo_id: str) -> None:
        """Take a photo off a page; it returns to the unused keeper pool."""
        page = self._page(page_id)
        if photo_id in page.photo_ids:
            page.photo_ids.remove(photo_id)
            self._layout_planner.recalculate_page(page, self._state.photos)
            self._sync_album()
            self.save()

    @_edit()
    def add_page(self, photo_id: str, after_page_id: str | None = None) -> AlbumPage:
        """Create a new page holding one unused keeper.

        Args:
            photo_id: Keeper to place on the new page.
            after_page_id: Insert after this page; append when ``None``.

        Returns:
            The new page.
        """
        photo = self._state.photos[photo_id]
        if not photo.is_selected:
            raise ValueError("Only keepers can be placed in the album")
        for other in self._state.pages:
            if photo_id in other.photo_ids:
                other.photo_ids.remove(photo_id)
                self._layout_planner.recalculate_page(other, self._state.photos)
        anchor = self._page(after_page_id) if after_page_id else None
        page = AlbumPage(
            page_id=new_id(),
            template=LayoutTemplate.HERO_SINGLE,
            photo_ids=[photo_id],
            cluster_id=anchor.cluster_id if anchor else photo.cluster_id,
        )
        index = self.page_index(after_page_id) + 1 if after_page_id else len(self._state.pages)
        self._state.pages.insert(index, page)
        self._sync_album()
        self.save()
        return page

    @_edit()
    def delete_page(self, page_id: str) -> None:
        """Delete a page; its photos return to the unused keeper pool."""
        page = self._page(page_id)
        page.photo_ids = []
        self._sync_album()
        self.save()

    @_edit()
    def move_page(self, page_id: str, offset: int) -> None:
        """Move a page earlier (-1) or later (+1) in the album."""
        index = self.page_index(page_id)
        target = index + offset
        pages = self._state.pages
        if 0 <= target < len(pages):
            pages[index], pages[target] = pages[target], pages[index]
            self.save()

    # ---------------------------------------------------------------- export

    def render_page_preview(
        self,
        page_id: str,
        options: ExportOptions,
        thumbnail_uri: Callable[[PhotoItem], str],
    ) -> str:
        """Render one page as a small HTML document for the studio preview.

        Args:
            page_id: Page to preview.
            options: Page format and crop mode.
            thumbnail_uri: Returns an image ``src`` for a photo (the UI
                passes its thumbnail cache).

        Returns:
            A complete HTML document sized to fit its viewport.
        """
        return self._exporter.render_preview(
            self._page(page_id), self._state.photos, options, thumbnail_uri
        )

    def export_album(
        self, options: ExportOptions | None = None, output_path: Path | None = None
    ) -> Path:
        """Export the album as a print-ready HTML file.

        Args:
            options: Title, format and image handling.
            output_path: Destination; defaults to
                ``<folder>/PhotoSeder_Album.html``. A file of that name that
                PhotoSeder did not write is kept, and ``_1`` is added.

        Returns:
            Path of the written file.

        Raises:
            ValueError: If the album has no pages.
        """
        if not self._state.pages:
            raise ValueError("The album has no pages yet; generate it first")
        return self._exporter.export(
            self._state.pages,
            self._state.photos,
            self._root,
            self._with_cover(options or ExportOptions()),
            _own_or_free(output_path or self._root / DEFAULT_ALBUM_FILENAME, _is_own_html),
        )

    def export_pdf(self, options: ExportOptions | None = None, target: Path | None = None) -> Path:
        """Export the album as a PDF, one page per album page.

        The pages are printed by the Edge or Chrome on this computer from a
        temporary portable album, so photos have the chosen print resolution.

        Raises:
            ValueError: If the album has no pages.
            BrowserNotFoundError: If there is no Edge or Chrome.
            OSError: If the PDF could not be made.
        """
        target = target or self._root / Path(DEFAULT_ALBUM_FILENAME).with_suffix(".pdf")
        with tempfile.TemporaryDirectory(
            prefix="photoseder-album-", ignore_cleanup_errors=True
        ) as folder:
            document = self.export_portable(options, Path(folder))
            return html_to_pdf(document, _own_or_free(target, is_own_pdf))

    def _with_cover(self, options: ExportOptions) -> ExportOptions:
        """Add the chosen cover photo to the options."""
        return dataclasses.replace(options, cover_photo_id=self._state.cover_photo_id)

    def missing_album_files(self) -> list[str]:
        """Names of album photos whose file is gone; they would print as empty frames."""
        photos = self._state.photos
        placed = [photos[pid] for page in self._state.pages for pid in page.photo_ids]
        return [p.rel_path for p in placed if not p.absolute_path(self._root).is_file()]

    def export_portable(
        self, options: ExportOptions | None = None, folder: Path | None = None
    ) -> Path:
        """Export the album as a self-contained folder (HTML + print-ready images).

        Args:
            options: Title, format, print resolution and extras.
            folder: Destination; defaults to ``<project>/PhotoSeder_Album_Portable``.

        Returns:
            Path of the ``album.html`` inside the folder.

        Raises:
            ValueError: If the album has no pages.
        """
        if not self._state.pages:
            raise ValueError("The album has no pages yet; generate it first")
        return self._exporter.export_portable(
            self._state.pages,
            self._state.photos,
            self._root,
            self._with_cover(options or ExportOptions(portable=True)),
            folder or self._root / DEFAULT_PORTABLE_FOLDER,
        )

    def print_quality_report(self, options: ExportOptions | None = None) -> list[PrintQuality]:
        """Print resolution (dpi) of every photo at its size on the album pages."""
        return self._exporter.print_quality(
            self._state.pages, self._state.photos, options or ExportOptions()
        )

    # ------------------------------------------------------------- autopilot

    def run_autopilot(
        self,
        *,
        max_photos_per_page: int = 4,
        chapter_breaks: bool = True,
        options: ExportOptions | None = None,
        output_path: Path | None = None,
        progress: ProgressCallback | None = None,
    ) -> Path:
        """Scan, curate, build the album and export it in one call.

        Args:
            max_photos_per_page: Upper bound per page (1-12).
            chapter_breaks: Start every event on a new page.
            options: Export options.
            output_path: Destination HTML file.
            progress: Optional analysis progress reporter.

        Returns:
            Path of the exported album.
        """
        self.scan_and_analyze(progress)
        self.generate_album(max_photos_per_page, chapter_breaks)
        return self.export_album(options, output_path)


def _is_own_html(path: Path) -> bool:
    """Whether an HTML file was exported by PhotoSeder."""
    try:
        with path.open(encoding="utf-8", errors="ignore") as stream:
            return GENERATOR_TAG in stream.read(2000)
    except OSError:
        return False


def _own_or_free(path: Path, is_ours: Callable[[Path], bool]) -> Path:
    """``path`` if it is free or our own earlier export, else the first free ``_N`` name."""
    candidate, counter = path, 0
    while candidate.exists() and not is_ours(candidate):
        counter += 1
        candidate = path.with_name(f"{path.stem}_{counter}{path.suffix}")
    return candidate
