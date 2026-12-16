"""Find the sub-folders of a project that hold photos (for folder-by-folder work).

After the photos were sorted into one folder per day, each of those folders can
be opened as its own project, so a thousand photos from ten days become ten
manageable batches.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from photoseder.domain.models import IMAGE_EXTENSIONS


@dataclass(frozen=True, slots=True)
class PhotoFolder:
    """A sub-folder and the number of photos directly inside it."""

    name: str
    path: Path
    photo_count: int


def count_photos(folder: Path) -> int:
    """Number of image files directly inside ``folder`` (not its sub-folders)."""
    try:
        with os.scandir(folder) as entries:
            return sum(
                1
                for entry in entries
                if entry.is_file()
                and not entry.name.startswith(".")
                and os.path.splitext(entry.name)[1].lower() in IMAGE_EXTENSIONS
            )
    except OSError:
        return 0


def list_photo_folders(root: Path) -> list[PhotoFolder]:
    """Immediate sub-folders of ``root`` that contain photos, sorted by name.

    Hidden folders and folders starting with ``_`` (PhotoSeder's own
    ``_Rejected_*`` folders) are skipped.
    """
    folders: list[PhotoFolder] = []
    try:
        with os.scandir(root) as entries:
            children = sorted(
                (e for e in entries if e.is_dir() and not e.name.startswith((".", "_"))),
                key=lambda e: e.name,
            )
    except OSError:
        return []
    for entry in children:
        count = count_photos(Path(entry.path))
        if count:
            folders.append(PhotoFolder(entry.name, Path(entry.path), count))
    return folders
