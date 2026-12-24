"""When a photo was taken, for files that do not say so in their EXIF.

Messaging apps strip EXIF and downloads get today's file time, which would put
years of photos on one day. Two other sources are read before falling back to
the file time:

* the ``.json`` file Google Takeout saves next to every photo, and
* the file name, for the common ``IMG-20230704-WA0001``, ``20230704_183012`` and
  ``Screenshot_2023-07-04-18-30-12`` patterns.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

_OLDEST_YEAR = 1990
#: Takeout cuts the name of the ``.json`` file (without the extension) here.
_TAKEOUT_NAME_LIMIT = 46
_MAX_SIDECAR_BYTES = 1_000_000

_DATE_IN_NAME = re.compile(
    r"(?<!\d)((?:19|20)\d{2})([-_.]?)(\d{2})\2(\d{2})"
    r"(?:(?:[-_ T.]|\s+at\s+)?(\d{2})[-_.:]?(\d{2})[-_.:]?(\d{2}))?(?!\d{5})(?=\D|\d{3}(?!\d)|$)"
)
_WHATSAPP_NUMBER = re.compile(r"WA(\d{4,})", re.IGNORECASE)
_COPY_NUMBER = re.compile(r"\((\d+)\)$")


def date_from_name(name: str) -> datetime | None:
    """Read the capture time from a file name; ``None`` when it holds none.

    A name with a date but no time gives noon. WhatsApp names carry a running
    number, which is added as seconds so the photos keep their order.
    """
    stem = Path(name).stem
    for match in _DATE_IN_NAME.finditer(stem):
        year, _, month, day, hour, minute, second = match.groups()
        try:
            if hour is not None:
                moment = datetime(*map(int, (year, month, day, hour, minute, second)))
            else:
                moment = datetime(int(year), int(month), int(day), 12)
        except ValueError:
            continue
        if not _OLDEST_YEAR <= moment.year <= datetime.now().year + 1:
            continue
        number = _WHATSAPP_NUMBER.search(stem)
        if hour is None and number:
            moment += timedelta(seconds=int(number.group(1)) % 36_000)
        return moment
    return None


def _split_copy_number(text: str) -> tuple[str, str]:
    """Split ``name(2)`` into ``("name", "2")``."""
    match = _COPY_NUMBER.search(text)
    return (text[: match.start()], match.group(1)) if match else (text, "")


@lru_cache(maxsize=256)
def _sidecar_names(folder: str, _mtime_ns: int) -> tuple[str, ...]:
    """The ``.json`` files of a folder (cached until the folder changes)."""
    try:
        return tuple(n for n in os.listdir(folder) if n.lower().endswith(".json"))
    except OSError:
        return ()


def find_takeout_sidecar(photo: Path) -> Path | None:
    """The Takeout ``.json`` that belongs to ``photo``, if there is one.

    Takeout names it ``IMG_1.jpg.json`` or ``IMG_1.jpg.supplemental-metadata.json``,
    cuts long names, and writes the copy ``IMG_1(2).jpg`` as ``IMG_1.jpg(2).json``.
    """
    try:
        names = _sidecar_names(str(photo.parent), photo.parent.stat().st_mtime_ns)
    except OSError:
        return None
    stem, number = _split_copy_number(photo.stem.removesuffix("-edited"))
    original = stem + photo.suffix
    for name in names:
        base, copy = _split_copy_number(name[: -len(".json")])
        whole = base == original or base.startswith(original + ".s")
        cut = len(base) >= _TAKEOUT_NAME_LIMIT - 4 and original.startswith(base)
        if copy == number and (whole or cut):
            return photo.parent / name
    return None


def date_from_takeout(photo: Path) -> datetime | None:
    """Capture time (local) stored by Google Photos next to the photo."""
    sidecar = find_takeout_sidecar(photo)
    if sidecar is None:
        return None
    try:
        if sidecar.stat().st_size > _MAX_SIDECAR_BYTES:
            return None
        data = json.loads(sidecar.read_text(encoding="utf-8"))
        return datetime.fromtimestamp(int(data["photoTakenTime"]["timestamp"]))
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return None


def fallback_date(photo: Path, file_time: float) -> datetime:
    """Best guess for a photo without an EXIF date: Google, then name, then file time."""
    return (
        date_from_takeout(photo) or date_from_name(photo.name) or datetime.fromtimestamp(file_time)
    )
