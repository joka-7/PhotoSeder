"""Safe physical folder organization with a reversible undo journal.

Architecture:
    :class:`FolderOrganizer` separates *planning* from *execution*.

    * :meth:`FolderOrganizer.plan` is pure: it maps photos to destination
      paths for a strategy and resolves name collisions, but never touches the
      disk. Its output is exactly what the UI shows as the dry run.
    * :meth:`FolderOrganizer.organize` executes a plan transaction by
      transaction and records the batch in ``.photoseder_journal.json``.
    * :meth:`FolderOrganizer.undo_last_operation` replays the most recent
      batch in reverse.

Safety rules:
    * Nothing is ever overwritten. A destination that exists on disk or is
      already claimed by the same plan gets a ``_1``, ``_2``, ... suffix.
    * The journal is written atomically (temporary file + ``os.replace``)
      *before* the first file is touched and again at the end, so a batch that
      was cut short leaves a journal that lists everything it meant to do.
      What was already done is recognised on the disk
      (:meth:`FolderOrganizer.recover_interrupted`), and the rest can be
      finished (:meth:`FolderOrganizer.resume`) or taken back.
    * The journal is a file in the photo folder, so it may come from someone
      else. Paths that lead out of the project folder are never used.
    * Undo of a ``MOVE`` moves the file back only if the original location is
      free. Undo of a ``COPY`` / ``HARDLINK`` deletes the destination only if
      it is still the very file the batch created (same inode and size), so a
      copy the user edited afterwards is kept.
    * Hard links cannot span volumes; such a transaction is planned (and
      shown in the dry run) as a ``COPY``, and an unexpected ``os.link``
      failure at execution time falls back to copying as well.
    * Directories created by a batch are removed on undo when empty.
"""

from __future__ import annotations

import contextlib
import dataclasses
import filecmp
import json
import os
from collections.abc import Callable, Collection, Sequence
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath, PureWindowsPath

from photoseder.domain.enums import (
    FileActionMode,
    OrganizationStrategy,
    RejectionCategory,
)
from photoseder.domain.models import (
    COMPANION_EXTENSIONS,
    EventCluster,
    FileTransaction,
    OperationBatch,
    OrganizeOptions,
    PhotoItem,
    new_id,
)
from photoseder.services.interfaces import ProgressCallback
from photoseder.services.safe_files import copy_file, move_file, write_text_safely

JOURNAL_FILENAME = ".photoseder_journal.json"
REJECTED_QUALITY_DIR = "_Rejected_Quality"
REJECTED_DUPLICATES_DIR = "_Rejected_Duplicates"
BEST_OF_DIR = "Best_Of"
BEST_OF_MIN_STARS = 4

#: Strategies whose result is a folder per photo, where companions can follow.
COMPANION_STRATEGIES = frozenset(
    {
        OrganizationStrategy.BY_DAY,
        OrganizationStrategy.BY_EVENT,
        OrganizationStrategy.BY_SCENE,
        OrganizationStrategy.BY_PAGE,
        OrganizationStrategy.CULL_REJECTED,
        OrganizationStrategy.RENAME_BY_DATE,
    }
)
#: How far (in time) a video may be from a keeper and still be filed with it.
COMPANION_TIME_TOLERANCE = timedelta(minutes=30)

_JOURNAL_VERSION = 2  # 2: paths relative to the project folder
_SKIPPED = "Skipped"


class FolderOrganizer:
    """Plans, executes and undoes file organization batches for one folder."""

    def __init__(self, root: Path) -> None:
        """Bind the organizer to a project folder.

        Args:
            root: Project folder; all destinations are created beneath it.
        """
        self._root = root
        self._journal_path = root / JOURNAL_FILENAME
        self._seen: tuple[object, OperationBatch | None] | None = None

    # ------------------------------------------------------------------ plan

    def plan(
        self,
        photos: Sequence[PhotoItem],
        clusters: Sequence[EventCluster],
        strategy: OrganizationStrategy,
        mode: FileActionMode,
        options: OrganizeOptions | None = None,
    ) -> list[FileTransaction]:
        """Compute the file operations for a strategy without touching disk.

        Strategy rules:
            * ``CULL_REJECTED``: rejected photos go to ``_Rejected_Quality/``
              (quality or manual rejections) or ``_Rejected_Duplicates/``
              (burst duplicates). A keeper that still sits in one of those
              folders (because the user restored it) returns to the root.
            * ``BY_DAY``: *every* photo (keeper or not) goes to a folder named
              after its capture date, ``YYYY-MM-DD``. Afterwards each day
              folder can be opened and culled on its own; there, the photos of
              that day are already where they belong.
            * ``BY_EVENT``: keepers go to ``<cluster title>/``.
            * ``BY_SCENE``: keepers go to ``Landscapes/``, ``Portraits/``,
              ``Groups/`` or ``General/``.
            * ``BEST_OF_HEROES``: keepers rated 4-5 stars go to ``Best_Of/``.
            * ``RENAME_BY_DATE``: every photo is renamed in place (always a
              move) to ``YYYY-MM-DD_HH-MM-SS.ext``.

        With ``options.max_per_folder`` each destination folder receives at
        most that many photos (counting those already inside it); the
        best-scoring candidates win.

        Photos already located in their target folder, or already copied to
        it, are skipped, which makes every strategy safe to run repeatedly.

        Args:
            photos: Photos to organize.
            clusters: Event clusters (used by ``BY_EVENT``).
            strategy: Organization strategy.
            mode: Requested file action.
            options: Folder limit and renaming switches.

        Returns:
            Transactions in deterministic (chronological) order.
        """
        options = options or OrganizeOptions()
        renaming = strategy is OrganizationStrategy.RENAME_BY_DATE
        if renaming:
            mode = FileActionMode.MOVE
        titles = {cluster.cluster_id: cluster.title for cluster in clusters}
        claimed: set[str] = set()
        transactions: list[FileTransaction] = []

        ordered = sorted(photos, key=lambda p: (p.captured_at, p.rel_path))
        allowed = self._within_folder_limit(ordered, strategy, titles, options)
        vacated = self._vacated_by_renaming(ordered, options) if renaming else set()
        placed: list[tuple[PhotoItem, Path, Path]] = []  # photo, its folder, its final path
        copied = self._copies() if mode is not FileActionMode.MOVE else {}
        for photo in ordered:
            if renaming:
                folder: str | None = _parent_folder(photo)
            else:
                folder = self._target_folder(photo, strategy, titles, options)
            if folder is None or photo.photo_id not in allowed:
                continue
            source = photo.absolute_path(self._root)
            target_dir = self._root / folder if folder else self._root
            rename = renaming or options.rename_by_date
            if source.parent == target_dir and not rename:
                placed.append((photo, target_dir, source))
                continue
            done = copied.get((os.path.normcase(str(source)), os.path.normcase(str(target_dir))))
            if done is not None:
                placed.append((photo, target_dir, done))
                continue

            if renaming and options.custom_names:
                chosen = options.custom_names.get(photo.photo_id)
                if chosen is None:
                    continue
                name = _safe_folder_name(chosen) + source.suffix.lower()
            elif rename:
                name = _dated_name(photo, options.keep_original_name)
            else:
                name = source.name
            position = options.page_positions.get(photo.photo_id)
            if options.number_in_page and position is not None:
                name = f"{position:02d}_{name}"
            destination = self._free_destination(target_dir / name, claimed, source, vacated)
            placed.append((photo, target_dir, destination))
            if destination == source:
                claimed.add(os.path.normcase(str(destination)))
                continue
            claimed.add(os.path.normcase(str(destination)))
            action, note = mode, ""
            if mode is FileActionMode.HARDLINK and not self._same_volume(source, target_dir):
                action = FileActionMode.COPY
                note = "Different volume: hard link not possible, copying instead"
            transactions.append(
                FileTransaction(
                    photo_id=photo.photo_id,
                    source=str(source),
                    destination=str(destination),
                    mode=action,
                    note=note,
                )
            )
        if options.include_companions and strategy in COMPANION_STRATEGIES:
            transactions.extend(
                self._plan_companions(placed, ordered, strategy, mode, options, claimed)
            )
        return self._in_free_order(transactions, claimed) if vacated else transactions

    def _vacated_by_renaming(
        self, photos: Sequence[PhotoItem], options: OrganizeOptions
    ) -> set[str]:
        """Current paths that become free because their photo gets another custom name.

        Without them, shifting ``Trip_001, Trip_002`` by one number would see
        every new name as taken and produce ``Trip_002_1``.
        """
        vacated: set[str] = set()
        for photo in photos:
            chosen = options.custom_names.get(photo.photo_id)
            source = photo.absolute_path(self._root)
            if chosen and _safe_folder_name(chosen) + source.suffix.lower() != source.name:
                vacated.add(os.path.normcase(str(source)))
        return vacated

    @staticmethod
    def _in_free_order(
        transactions: Sequence[FileTransaction], claimed: set[str]
    ) -> list[FileTransaction]:
        """Order renames so each one finds its new name already free.

        When names go round in a circle (two photos swapping names), one file
        steps aside to a temporary name first.
        """
        waiting = {os.path.normcase(tx.source): tx for tx in transactions}
        ordered: list[FileTransaction] = []
        while waiting:
            ready = [
                key
                for key, tx in waiting.items()
                if os.path.normcase(tx.destination) not in waiting
                or os.path.normcase(tx.destination) == key
            ]
            if ready:
                ordered.extend(waiting.pop(key) for key in ready)
                continue
            key, blocked = next(iter(waiting.items()))
            aside = FolderOrganizer._free_destination(
                Path(blocked.source).with_name(f"_renaming_{Path(blocked.source).name}"), claimed
            )
            claimed.add(os.path.normcase(str(aside)))
            ordered.append(dataclasses.replace(blocked, destination=str(aside)))
            del waiting[key]
            waiting[os.path.normcase(str(aside))] = dataclasses.replace(blocked, source=str(aside))
        return ordered

    # ------------------------------------------------------------ companions

    def _find_companions(self) -> list[Path]:
        """Every video, RAW and ``.xmp`` file under the project (hidden names skipped)."""
        found: list[Path] = []
        for directory, subdirs, files in os.walk(self._root):
            subdirs[:] = sorted(d for d in subdirs if not d.startswith("."))
            for name in sorted(files):
                if not name.startswith(".") and Path(name).suffix.lower() in COMPANION_EXTENSIONS:
                    found.append(Path(directory) / name)
        return found

    def _plan_companions(
        self,
        placed: Sequence[tuple[PhotoItem, Path, Path]],
        everything: Sequence[PhotoItem],
        strategy: OrganizationStrategy,
        mode: FileActionMode,
        options: OrganizeOptions,
        claimed: set[str],
    ) -> list[FileTransaction]:
        """Plan the moves of videos, RAW files and sidecars that belong with photos.

        A companion is matched, in this order, by
            1. *file name stem* - ``IMG_0001.dng``, ``IMG_0001.xmp`` or
               ``IMG_0001.mov`` next to ``IMG_0001.jpg`` follow that photo, and
               are renamed with it when files are renamed by date;
            2. *file timestamp* (``BY_EVENT`` and ``BY_DAY`` only) - any other
               video or RAW file goes to the folder of the keeper taken closest
               in time (within :data:`COMPANION_TIME_TOLERANCE`), or to its
               date folder for ``BY_DAY``.
        """
        rename = strategy is OrganizationStrategy.RENAME_BY_DATE or options.rename_by_date
        stems: dict[tuple[Path, str], tuple[PhotoItem, Path, Path]] = {}
        for entry in placed:
            photo = entry[0]
            source = photo.absolute_path(self._root)
            stems.setdefault((source.parent, source.stem.lower()), entry)
        every_photo_stem = {
            (p.absolute_path(self._root).parent, p.absolute_path(self._root).stem.lower())
            for p in everything
        }
        by_time = sorted((entry for entry in placed), key=lambda e: e[0].captured_at)

        transactions: list[FileTransaction] = []
        copied = self._copies() if mode is not FileActionMode.MOVE else {}
        for companion in self._find_companions():
            entry = stems.get((companion.parent, companion.stem.lower()))
            target_dir: Path | None = None
            new_name = companion.name
            owner = ""
            if entry is not None:
                photo, target_dir, final = entry
                owner = photo.name
                if rename:
                    new_name = final.stem + companion.suffix.lower()
            elif (companion.parent, companion.stem.lower()) not in every_photo_stem and (
                strategy in (OrganizationStrategy.BY_EVENT, OrganizationStrategy.BY_DAY)
                and companion.suffix.lower() != ".xmp"
            ):
                moment = datetime.fromtimestamp(companion.stat().st_mtime)
                if strategy is OrganizationStrategy.BY_DAY:
                    day = f"{moment:%Y-%m-%d}"
                    target_dir = self._root if day == self._root.name else self._root / day
                else:
                    nearest = min(
                        by_time,
                        key=lambda e: abs(e[0].captured_at - moment),
                        default=None,
                    )
                    if nearest and abs(nearest[0].captured_at - moment) <= COMPANION_TIME_TOLERANCE:
                        target_dir, owner = nearest[1], nearest[0].name
                if target_dir is not None and rename:
                    new_name = f"{moment:%Y-%m-%d_%H-%M-%S}{companion.suffix.lower()}"
            if target_dir is None:
                continue
            if companion.parent == target_dir and new_name == companion.name:
                continue
            if (os.path.normcase(str(companion)), os.path.normcase(str(target_dir))) in copied:
                continue
            destination = self._free_destination(target_dir / new_name, claimed, own=companion)
            claimed.add(os.path.normcase(str(destination)))
            if destination == companion:
                continue
            action, note = mode, "Companion" + (f" of {owner}" if owner else " (by timestamp)")
            if action is FileActionMode.HARDLINK and not self._same_volume(companion, target_dir):
                action = FileActionMode.COPY
                note += "; different volume: copying instead"
            transactions.append(
                FileTransaction(
                    photo_id="",  # not a photo: PhotoSeder keeps no state for it
                    source=str(companion),
                    destination=str(destination),
                    mode=action,
                    note=note,
                )
            )
        return transactions

    def _within_folder_limit(
        self,
        ordered: Sequence[PhotoItem],
        strategy: OrganizationStrategy,
        titles: dict[str, str],
        options: OrganizeOptions,
    ) -> set[str]:
        """Ids of the photos that may be placed, honouring ``max_per_folder``."""
        limit = options.max_per_folder
        if (
            limit is None
            or strategy is OrganizationStrategy.CULL_REJECTED
            or strategy is OrganizationStrategy.RENAME_BY_DATE
            or strategy is OrganizationStrategy.BY_DAY
            or strategy is OrganizationStrategy.BY_PAGE
        ):
            return {photo.photo_id for photo in ordered}

        by_folder: dict[str, list[PhotoItem]] = {}
        for photo in ordered:
            folder = self._target_folder(photo, strategy, titles, options)
            if folder is not None:
                by_folder.setdefault(folder, []).append(photo)

        allowed: set[str] = set()
        for folder, candidates in by_folder.items():
            target_dir = self._root / folder if folder else self._root
            inside = [p for p in candidates if p.absolute_path(self._root).parent == target_dir]
            already = {p.photo_id for p in inside}
            outside = [p for p in candidates if p.photo_id not in already]
            outside.sort(key=lambda p: p.metrics.overall_score, reverse=True)
            room = max(limit - len(inside), 0)
            allowed.update(p.photo_id for p in outside[:room])
            allowed.update(p.photo_id for p in inside)
        return allowed

    def skipped_by_limit(
        self,
        photos: Sequence[PhotoItem],
        clusters: Sequence[EventCluster],
        strategy: OrganizationStrategy,
        options: OrganizeOptions,
    ) -> int:
        """How many candidate photos ``max_per_folder`` leaves out."""
        titles = {cluster.cluster_id: cluster.title for cluster in clusters}
        ordered = sorted(photos, key=lambda p: (p.captured_at, p.rel_path))
        allowed = self._within_folder_limit(ordered, strategy, titles, options)
        return sum(
            1
            for p in ordered
            if self._target_folder(p, strategy, titles, options) is not None
            and p.photo_id not in allowed
        )

    def _target_folder(
        self,
        photo: PhotoItem,
        strategy: OrganizationStrategy,
        titles: dict[str, str],
        options: OrganizeOptions,
    ) -> str | None:
        """Return the destination folder name, ``""`` for the root or ``None``.

        ``None`` means the strategy does not apply to this photo.
        """
        match strategy:
            case OrganizationStrategy.BY_PAGE:
                return options.page_folders.get(photo.photo_id)
            case OrganizationStrategy.CULL_REJECTED:
                if photo.is_selected:
                    top = photo.rel_path.split("/", 1)[0]
                    in_rejected = "/" in photo.rel_path and top in (
                        REJECTED_QUALITY_DIR,
                        REJECTED_DUPLICATES_DIR,
                    )
                    return "" if in_rejected else None
                if photo.rejection_category is RejectionCategory.DUPLICATE:
                    return REJECTED_DUPLICATES_DIR
                return REJECTED_QUALITY_DIR
            case OrganizationStrategy.BY_DAY:
                day = f"{photo.captured_at:%Y-%m-%d}"
                return "" if day == self._root.name else day
            case OrganizationStrategy.BY_EVENT:
                if not photo.is_selected or photo.cluster_id is None:
                    return None
                return _safe_folder_name(titles.get(photo.cluster_id, photo.cluster_id))
            case OrganizationStrategy.BY_SCENE:
                return photo.scene.folder_name if photo.is_selected else None
            case OrganizationStrategy.BEST_OF_HEROES:
                if photo.is_selected and photo.star_rating >= BEST_OF_MIN_STARS:
                    return BEST_OF_DIR
                return None
        return None

    @staticmethod
    def _free_destination(
        candidate: Path,
        claimed: set[str],
        own: Path | None = None,
        vacated: Collection[str] = (),
    ) -> Path:
        """Return ``candidate`` or the first ``stem_N`` variant that is free.

        ``own`` is the file being moved: a destination equal to it counts as
        free, so a file that already has the right name is left alone. Paths in
        ``vacated`` are occupied now but will be free when the batch runs.
        """
        destination = candidate
        counter = 0
        while os.path.normcase(str(destination)) in claimed or (
            os.path.lexists(destination)
            and destination != own
            and os.path.normcase(str(destination)) not in vacated
        ):
            counter += 1
            destination = candidate.with_name(f"{candidate.stem}_{counter}{candidate.suffix}")
        return destination

    @staticmethod
    def _same_volume(source: Path, target_dir: Path) -> bool:
        """Check whether a hard link from ``source`` into ``target_dir`` works."""
        existing = target_dir
        while not existing.exists() and existing != existing.parent:
            existing = existing.parent
        try:
            return source.stat().st_dev == existing.stat().st_dev
        except OSError:
            return False

    # --------------------------------------------------------------- execute

    def organize(
        self,
        photos: Sequence[PhotoItem],
        clusters: Sequence[EventCluster],
        strategy: OrganizationStrategy,
        mode: FileActionMode,
        options: OrganizeOptions | None = None,
        *,
        dry_run: bool = False,
        progress: ProgressCallback | None = None,
        stop: Callable[[], bool] | None = None,
    ) -> OperationBatch:
        """Plan and (unless ``dry_run``) execute and journal a batch.

        Args:
            photos: Photos to organize.
            clusters: Event clusters (used by ``BY_EVENT``).
            strategy: Organization strategy.
            mode: Requested file action.
            options: Folder limit and renaming switches.
            dry_run: When ``True`` only the plan is returned; nothing is
                written to disk or to the journal.
            progress: Optional ``(done, total, file name)`` reporter.
            stop: Asked before every file; ``True`` ends the batch there. What
                was not reached stays pending (:meth:`pending`).

        Returns:
            The batch; each transaction's ``executed`` flag and ``note``
            report what actually happened.
        """
        batch = OperationBatch(
            batch_id=new_id(),
            created_at=datetime.now(),
            strategy=strategy,
            mode=FileActionMode.MOVE if strategy is OrganizationStrategy.RENAME_BY_DATE else mode,
            transactions=self.plan(photos, clusters, strategy, mode, options),
            dry_run=dry_run,
        )
        if dry_run or not batch.transactions:
            return batch

        journal = self._read_journal()
        journal.append(batch)
        self._run(batch, journal, progress, stop)
        return batch

    def _run(
        self,
        batch: OperationBatch,
        journal: list[OperationBatch],
        progress: ProgressCallback | None,
        stop: Callable[[], bool] | None,
    ) -> None:
        """Carry out what is pending in ``batch``, the last one of ``journal``."""
        batch.created_dirs = self._folders_to_create(batch)
        self._write_journal(journal)
        waiting = self.pending(batch)
        done_before = len(batch.transactions) - len(waiting)
        try:
            for index, transaction in enumerate(waiting, start=1):
                if stop is not None and stop():
                    break
                self._execute(transaction)
                if progress is not None:
                    progress(
                        done_before + index,
                        len(batch.transactions),
                        Path(transaction.destination).name,
                    )
        finally:
            batch.created_dirs = [d for d in batch.created_dirs if os.path.isdir(d)]
            if batch.executed_count == 0 and not batch.created_dirs:
                journal.remove(batch)
            # The files are where they are: a list that cannot be written now is
            # corrected from the disk the next time it is needed.
            with contextlib.suppress(OSError):
                self._write_journal(journal)

    @staticmethod
    def pending(batch: OperationBatch) -> list[FileTransaction]:
        """What a batch that was cut short did not get to."""
        return [t for t in batch.transactions if not t.executed and not t.note.startswith(_SKIPPED)]

    def unfinished(self) -> OperationBatch | None:
        """The last batch, if it was cut short."""
        batch = self.last_batch()
        return batch if batch is not None and self.pending(batch) else None

    def resume(
        self, progress: ProgressCallback | None = None, stop: Callable[[], bool] | None = None
    ) -> OperationBatch | None:
        """Finish the last batch, exactly as it was planned."""
        self.recover_interrupted()
        journal = self._read_journal()
        if not journal or not self.pending(journal[-1]):
            return None
        batch = journal[-1]
        self._run(batch, journal, progress, stop)
        return batch

    def settle(self) -> None:
        """Leave a batch that was cut short as it is: forget what it did not get to."""
        self.recover_interrupted()
        journal = self._read_journal()
        if not journal:
            return
        batch = journal[-1]
        waiting = {id(t) for t in self.pending(batch)}
        batch.transactions = [t for t in batch.transactions if id(t) not in waiting]
        if not batch.executed_count:
            journal.pop()
        self._write_journal(journal)

    def _folders_to_create(self, batch: OperationBatch) -> list[str]:
        """Every folder the batch needs and has made or will make, outer ones first."""
        folders = dict.fromkeys(batch.created_dirs)
        for parent in {Path(t.destination).parent for t in self.pending(batch)}:
            current = parent
            while not current.exists():
                folders[str(current)] = None
                current = current.parent
        return sorted(folders, key=len)

    def _execute(self, transaction: FileTransaction) -> None:
        """Perform one transaction, recording the outcome on it."""
        source = Path(transaction.source)
        destination = Path(transaction.destination)
        try:
            if not source.is_file():
                raise FileNotFoundError("Source file is missing")
            if os.path.lexists(destination):
                raise FileExistsError("Destination already exists")
            destination.parent.mkdir(parents=True, exist_ok=True)

            match transaction.mode:
                case FileActionMode.MOVE:
                    move_file(source, destination)
                case FileActionMode.COPY:
                    copy_file(source, destination)
                case FileActionMode.HARDLINK:
                    try:
                        os.link(source, destination)
                    except OSError as exc:
                        copy_file(source, destination)
                        transaction.mode = FileActionMode.COPY
                        transaction.note = f"Hard link failed ({exc}); copied instead"
            stat = destination.stat()
            transaction.dest_inode = stat.st_ino
            transaction.dest_size = stat.st_size
            transaction.executed = True
        except OSError as exc:
            transaction.executed = False
            transaction.note = f"{_SKIPPED}: {exc}"

    # ------------------------------------------------------------------ undo

    def can_undo(self) -> bool:
        """Return ``True`` when the journal holds a batch to undo."""
        return self.last_batch() is not None

    def last_batch(self) -> OperationBatch | None:
        """Return the most recent journaled batch without undoing it.

        The screen asks this all the time, so the answer is remembered for as
        long as the journal file stays the same.
        """
        try:
            stat = self._journal_path.stat()
        except OSError:
            return None
        signature = (stat.st_ino, stat.st_mtime_ns, stat.st_size)
        if self._seen is None or self._seen[0] != signature:
            journal = self._read_journal()
            self._seen = (signature, journal[-1] if journal else None)
        return self._seen[1]

    def recover_interrupted(self) -> OperationBatch | None:
        """Notice operations of the last batch that a crash left unrecorded.

        The journal is not rewritten after every single file, so after a crash
        some finished operations are still marked as pending. The disk tells
        which ones: a moved file is gone from its source and present at its
        destination; a finished copy is identical to its source.

        Returns:
            The corrected batch, or ``None`` when nothing had to be corrected.
        """
        journal = self._read_journal()
        if not journal:
            return None
        batch = journal[-1]
        found = False
        for transaction in batch.transactions:
            if transaction.executed or transaction.note.startswith(_SKIPPED):
                continue
            if self._was_completed(transaction):
                stat = Path(transaction.destination).stat()
                transaction.dest_inode, transaction.dest_size = stat.st_ino, stat.st_size
                transaction.executed = found = True
        if not found:
            return None
        self._write_journal(journal)
        return batch

    @staticmethod
    def _was_completed(transaction: FileTransaction) -> bool:
        """Whether the disk shows that a pending operation did take place."""
        source, destination = Path(transaction.source), Path(transaction.destination)
        try:
            if not destination.is_file():
                return False
            if transaction.mode is FileActionMode.MOVE:
                return not os.path.lexists(source)
            return source.is_file() and (
                os.path.samefile(source, destination)
                or filecmp.cmp(source, destination, shallow=False)
            )
        except OSError:
            return False

    def undo_last_operation(
        self, progress: ProgressCallback | None = None
    ) -> OperationBatch | None:
        """Revert the most recent journaled batch.

        Transactions are reverted in reverse order. After the call, each
        transaction's ``executed`` flag is ``False`` if it was reverted and
        stays ``True`` (with an explanatory ``note``) if it could not be.

        Args:
            progress: Optional ``(done, total, file name)`` reporter.

        Returns:
            The reverted batch, or ``None`` when the journal is empty.
        """
        self.recover_interrupted()
        journal = self._read_journal()
        if not journal:
            return None
        batch = journal.pop()

        executed = [t for t in reversed(batch.transactions) if t.executed]
        for index, transaction in enumerate(executed, start=1):
            self._revert(transaction)
            if progress is not None:
                progress(index, len(executed), Path(transaction.source).name)
        for directory in sorted(batch.created_dirs, key=len, reverse=True):
            try:
                os.rmdir(directory)
            except OSError:
                # Not empty (or already gone): leave it in place.
                continue
        self._write_journal(journal)
        return batch

    @staticmethod
    def _revert(transaction: FileTransaction) -> None:
        """Undo one executed transaction if it is safe to do so."""
        source = Path(transaction.source)
        destination = Path(transaction.destination)
        try:
            if not os.path.lexists(destination):
                if transaction.mode is FileActionMode.MOVE and source.is_file():
                    # An undo that was cut short had already brought it back.
                    transaction.executed, transaction.note = False, "Reverted"
                    return
                transaction.note = "Undo skipped: destination no longer exists"
                return
            if transaction.mode is FileActionMode.MOVE:
                if os.path.lexists(source):
                    transaction.note = "Undo skipped: original location is occupied"
                    return
                source.parent.mkdir(parents=True, exist_ok=True)
                move_file(destination, source)
            else:
                stat = destination.stat()
                unchanged = (
                    stat.st_ino == transaction.dest_inode and stat.st_size == transaction.dest_size
                )
                if not unchanged:
                    transaction.note = "Undo skipped: copy was modified, kept"
                    return
                destination.unlink()
            transaction.executed = False
            transaction.note = "Reverted"
        except OSError as exc:
            transaction.note = f"Undo failed: {exc}"

    # --------------------------------------------------------------- journal

    def _relative_batch(self, batch: OperationBatch) -> OperationBatch:
        """Copy of ``batch`` with every path relative to the project folder.

        The journal lives in the project folder, so relative paths keep undo
        working when the user moves or renames the folder that contains it.
        """
        root = self._root
        return dataclasses.replace(
            batch,
            transactions=[
                dataclasses.replace(
                    t,
                    source=_to_relative(t.source, root),
                    destination=_to_relative(t.destination, root),
                )
                for t in batch.transactions
            ],
            created_dirs=[_to_relative(d, root) for d in batch.created_dirs],
        )

    def _absolute_batch(self, batch: OperationBatch) -> OperationBatch:
        """Inverse of :meth:`_relative_batch`; also accepts legacy absolute journals."""
        root = self._root
        return dataclasses.replace(
            batch,
            transactions=[
                dataclasses.replace(
                    t,
                    source=_to_absolute(t.source, root),
                    destination=_to_absolute(t.destination, root),
                )
                for t in batch.transactions
            ],
            created_dirs=[_to_absolute(d, root) for d in batch.created_dirs],
        )

    def linked_copies(self) -> set[str]:
        """Absolute paths of copies/hardlinks created by journaled batches.

        The scanner excludes these so a ``Best_Of`` or by-scene *copy* is not
        re-ingested as a new photo (and immediately flagged as a duplicate).
        """
        return {
            transaction.destination
            for batch in self._read_journal()
            for transaction in batch.transactions
            if transaction.executed and transaction.mode is not FileActionMode.MOVE
        }

    def _copies(self) -> dict[tuple[str, str], Path]:
        """Copies and hard links that are still there: ``(source, folder) -> copy``."""
        return {
            (os.path.normcase(t.source), os.path.normcase(os.path.dirname(t.destination))): Path(
                t.destination
            )
            for batch in self._read_journal()
            for t in batch.transactions
            if t.executed and t.mode is not FileActionMode.MOVE and os.path.lexists(t.destination)
        }

    def _read_journal(self) -> list[OperationBatch]:
        """Load all journaled batches; a missing or corrupt file yields none.

        A corrupt journal is set aside as ``.photoseder_journal.json.corrupt``
        instead of being overwritten by the next batch.
        """
        try:
            raw = json.loads(self._journal_path.read_text(encoding="utf-8"))
            batches = [
                self._absolute_batch(OperationBatch.from_dict(b)) for b in raw.get("batches", [])
            ]
        except (FileNotFoundError, PermissionError):
            return []
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            try:
                os.replace(
                    self._journal_path,
                    self._journal_path.with_name(self._journal_path.name + ".corrupt"),
                )
            except OSError:
                return []
            return []
        return [batch for batch in map(self._confined, batches) if batch.transactions]

    def _confined(self, batch: OperationBatch) -> OperationBatch:
        """Drop every journaled path that leads out of the project folder."""
        root = os.path.realpath(self._root)

        def inside(path: str) -> bool:
            # The last part is not resolved: a link is moved or removed itself.
            head, tail = os.path.split(path)
            if tail in ("", ".", ".."):
                return False
            return Path(os.path.realpath(head)).is_relative_to(root)

        return dataclasses.replace(
            batch,
            transactions=[
                t for t in batch.transactions if inside(t.source) and inside(t.destination)
            ],
            created_dirs=[d for d in batch.created_dirs if inside(d)],
        )

    def _write_journal(self, batches: list[OperationBatch]) -> None:
        """Persist the journal atomically, or delete it when empty."""
        if not batches:
            self._journal_path.unlink(missing_ok=True)
            return
        payload = {
            "version": _JOURNAL_VERSION,
            "batches": [self._relative_batch(batch).to_dict() for batch in batches],
        }
        write_text_safely(self._journal_path, json.dumps(payload, ensure_ascii=False, indent=1))


def _is_absolute(path: str) -> bool:
    """Whether ``path`` is absolute in either POSIX or Windows notation."""
    return PurePosixPath(path).is_absolute() or PureWindowsPath(path).is_absolute()


def _to_relative(path: str, root: Path) -> str:
    """Express ``path`` relative to ``root`` (POSIX separators) when it lies inside it."""
    try:
        return Path(path).relative_to(root).as_posix()
    except ValueError:
        return path  # outside the project: only an absolute path can name it


def _to_absolute(path: str, root: Path) -> str:
    """Resolve a journaled path; legacy absolute paths are used as they are."""
    return path if _is_absolute(path) else str(root / path)


def _parent_folder(photo: PhotoItem) -> str:
    """Folder of a photo relative to the project root (``""`` for the root)."""
    return photo.rel_path.rsplit("/", 1)[0] if "/" in photo.rel_path else ""


def _dated_name(photo: PhotoItem, keep_original: bool) -> str:
    """Build ``YYYY-MM-DD_HH-MM-SS[_old-name].ext`` from the capture time."""
    suffix = Path(photo.name).suffix.lower()
    name = f"{photo.captured_at:%Y-%m-%d_%H-%M-%S}"
    if keep_original:
        stem = Path(photo.name).stem
        if not stem.startswith(name):
            name = f"{name}_{_safe_folder_name(stem)}"
    return name + suffix


def _safe_folder_name(name: str) -> str:
    """Replace characters that are invalid in folder names on any OS."""
    cleaned = "".join("_" if ch in '<>:"/\\|?*' or ord(ch) < 32 else ch for ch in name)
    return cleaned.strip(" .") or "Untitled"
