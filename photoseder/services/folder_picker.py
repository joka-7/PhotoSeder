"""Ask the operating system's own folder dialog (Explorer on Windows) for a folder.

PhotoSeder runs on the user's machine, so the dialog can be shown straight from
the local server. It runs in a separate process because the dialog toolkit must
own its main thread, which a web server thread cannot offer.
"""

from __future__ import annotations

import subprocess
import sys


def show_dialog(title: str) -> str:
    """Show the folder dialog in this process and return the choice ('' if cancelled)."""
    import tkinter
    from tkinter import filedialog

    root = tkinter.Tk()
    root.withdraw()
    try:
        root.attributes("-topmost", True)
    except tkinter.TclError:
        pass
    chosen = filedialog.askdirectory(title=title, mustexist=True) or ""
    root.destroy()
    return str(chosen)


def emit(text: str) -> None:
    """Write ``text`` and a newline to stdout as UTF-8, whatever the console's code page.

    On Windows a pipe defaults to the ANSI code page (cp1252), which cannot hold
    Hebrew letters in a folder name; :func:`pick_folder` reads the bytes as UTF-8.
    """
    data = f"{text}\n".encode()
    buffer = getattr(sys.stdout, "buffer", None)
    if buffer is None:
        sys.stdout.write(data.decode())
    else:
        buffer.write(data)
        buffer.flush()


def _command(title: str) -> list[str]:
    # The packaged program is its own interpreter, so it is asked by flag.
    if getattr(sys, "frozen", False):
        return [sys.executable, "--pick-folder", title]
    return [sys.executable, "-m", "photoseder.launcher", "--pick-folder", title]


def pick_folder(title: str = "PhotoSeder") -> str | None:
    """Show the folder dialog and return the chosen path, or None if cancelled or unavailable."""
    try:
        done = subprocess.run(_command(title), capture_output=True, timeout=600, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    lines = done.stdout.decode("utf-8", errors="replace").strip().splitlines()
    return lines[-1].strip() or None if lines else None
