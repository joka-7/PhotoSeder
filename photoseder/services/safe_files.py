"""File steps that survive a file being held open for a moment.

On Windows an antivirus scan, a cloud folder or a preview window can hold a
file for a fraction of a second, and renaming it then fails. Waiting briefly
and trying again is enough in practice.
"""

from __future__ import annotations

import errno
import os
import shutil
import time
from collections.abc import Callable
from pathlib import Path

_WAITS = (0.05, 0.1, 0.2, 0.4, 0.8)
_OTHER_VOLUME_WINDOWS = 17  # ERROR_NOT_SAME_DEVICE


def _patiently(step: Callable[[], None]) -> None:
    """Run ``step``, trying again while the file is in use."""
    for wait in _WAITS:
        try:
            step()
        except PermissionError:
            time.sleep(wait)
        else:
            return
    step()


def replace_file(temporary: Path, target: Path) -> None:
    """Swap a finished temporary file in place of ``target``."""
    _patiently(lambda: os.replace(temporary, target))


def write_text_safely(target: Path, text: str) -> None:
    """Write a whole text file so that it is either the old or the new one."""
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    replace_file(temporary, target)


def move_file(source: Path, destination: Path) -> None:
    """Move one file; afterwards it is in exactly one of the two places.

    The caller has checked that ``destination`` is free. A file that stays in
    use is left where it was, without a second copy at the destination.
    """
    try:
        _patiently(lambda: os.rename(source, destination))
    except OSError as exc:
        other_volume = (
            exc.errno == errno.EXDEV or getattr(exc, "winerror", None) == _OTHER_VOLUME_WINDOWS
        )
        if not other_volume:
            raise
        copy_file(source, destination)
        try:
            _patiently(source.unlink)
        except OSError:
            destination.unlink(missing_ok=True)
            raise


def copy_file(source: Path, destination: Path) -> None:
    """Copy one file; a copy that was cut short never carries the final name."""
    partial = destination.with_name(f".{destination.name}.part")
    try:
        shutil.copy2(source, partial)
        _patiently(lambda: os.rename(partial, destination))
    except OSError:
        partial.unlink(missing_ok=True)
        raise
