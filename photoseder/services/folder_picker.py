"""Ask the operating system's own folder dialog (Explorer on Windows) for a folder.

PhotoSeder runs on the user's machine, so the dialog can be shown straight from
the local server. It runs in a separate process because the dialog toolkit must
own its main thread, which a web server thread cannot offer.
"""

from __future__ import annotations

import subprocess
import sys

_SCRIPT = """
import sys
import tkinter
from tkinter import filedialog
root = tkinter.Tk()
root.withdraw()
try:
    root.attributes("-topmost", True)
except tkinter.TclError:
    pass
print(filedialog.askdirectory(title=sys.argv[1], mustexist=True) or "")
"""


def pick_folder(title: str = "PhotoSeder") -> str | None:
    """Show the folder dialog and return the chosen path, or None if cancelled or unavailable."""
    try:
        done = subprocess.run(
            [sys.executable, "-c", _SCRIPT, title],
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    chosen = done.stdout.strip().splitlines()[-1].strip() if done.stdout.strip() else ""
    return chosen or None
