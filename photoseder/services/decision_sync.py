"""Carry manual decisions between a main folder and its day folders.

Every folder that was opened has its own state file. Someone who sorts photos
into day folders and reviews them one by one would otherwise find none of those
choices when returning to the main folder to build the album. On every scan the
decisions of the folders above and below are compared, and for each photo the
one made last wins.

Only decisions made by hand travel. Automatic ones follow from each folder's
own settings and are recomputed there.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from photoseder.domain.models import ANALYSIS_VERSION, PhotoItem, ProjectState
from photoseder.services.state_manager import STATE_FILENAME, JsonStateStore

#: How many levels above a folder its main folder may be.
_LEVELS_UP = 3


def nearest_parent_state(root: Path) -> ProjectState | None:
    """State of the closest opened folder that contains ``root``."""
    for folder in root.parents[:_LEVELS_UP]:
        if (folder / STATE_FILENAME).is_file():
            return JsonStateStore().peek(folder)
    return None


def _child_states(root: Path, photos: Iterable[PhotoItem]) -> list[ProjectState]:
    """States of the opened folders inside ``root`` that hold any of its photos."""
    folders: set[Path] = set()
    for photo in photos:
        for parent in photo.absolute_path(root).parents:
            if parent == root or parent in folders:
                break
            folders.add(parent)
    states = [
        JsonStateStore().peek(folder)
        for folder in sorted(folders)
        if (folder / STATE_FILENAME).is_file()
    ]
    return [state for state in states if state is not None]


def _is_newer(theirs: PhotoItem, mine: PhotoItem) -> bool:
    """Whether the other folder holds the later decision."""
    if theirs.decided_at != mine.decided_at:
        return theirs.decided_at > mine.decided_at
    # Decisions made before times were recorded: a choice beats no choice.
    return theirs.selection_locked and not mine.selection_locked


def _take_over(theirs: PhotoItem, mine: PhotoItem) -> None:
    """Copy every manual decision of ``theirs`` onto ``mine``."""
    mine.selection_locked = theirs.selection_locked
    mine.fitted = theirs.fitted
    if theirs.selection_locked:
        mine.is_selected = theirs.is_selected
        mine.rejection_category = theirs.rejection_category
        mine.rejection_reason = theirs.rejection_reason
    mine.scene_locked = theirs.scene_locked
    if theirs.scene_locked:
        mine.scene = theirs.scene
    mine.rating_locked = theirs.rating_locked
    if theirs.rating_locked:
        mine.star_rating = theirs.star_rating
    mine.caption = theirs.caption
    mine.focal_locked = theirs.focal_locked
    if theirs.focal_locked:
        mine.focal_x, mine.focal_y = theirs.focal_x, theirs.focal_y
    mine.decided_at = theirs.decided_at


def _pull_dates(parent: ProjectState, mine: dict[Path, PhotoItem]) -> None:
    """Take capture dates from the main folder.

    Google Takeout's date files stay behind when photos are sorted into day
    folders, so only the main folder may know when a photo was taken.
    """
    if parent.analysis_version != ANALYSIS_VERSION:
        return
    for known in parent.photos.values():
        photo = mine.get(known.absolute_path(parent.root))
        if photo is not None and photo.fingerprint == known.fingerprint:
            photo.captured_at = known.captured_at


def pull_decisions(state: ProjectState) -> int:
    """Take over newer decisions from the folders above and below.

    Returns:
        How many photos were updated.
    """
    root = state.root
    mine = {photo.absolute_path(root): photo for photo in state.photos.values()}
    related = _child_states(root, state.photos.values())
    parent = nearest_parent_state(root)
    if parent is not None:
        related.append(parent)
        _pull_dates(parent, mine)
    updated: set[str] = set()
    for other in related:
        for theirs in other.photos.values():
            photo = mine.get(theirs.absolute_path(other.root))
            if photo is not None and _is_newer(theirs, photo):
                _take_over(theirs, photo)
                updated.add(photo.photo_id)
    return len(updated)
