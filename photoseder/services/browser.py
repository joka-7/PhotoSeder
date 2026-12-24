"""The Edge or Chrome already on this computer: finding it, and printing with it.

Windows always has Edge. PhotoSeder uses it to show its own window and to turn
the exported album into a PDF, which gives exactly the pages the album shows,
with real text in any language. Nothing is sent anywhere: the browser opens a
local file with a throw-away profile.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

_BROWSER_PATHS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
)
_BROWSER_NAMES = ("msedge", "microsoft-edge", "google-chrome", "chromium", "chrome")
_PRINT_TIMEOUT_SECONDS = 600

#: Comment appended to every PDF we write, to tell our files from the user's own.
PDF_MARK = b"\n%PhotoSeder\n"


class BrowserNotFoundError(RuntimeError):
    """No Edge or Chrome is installed."""


def find_browser() -> str | None:
    """Return a Chromium-based browser, or ``None`` when there is none."""
    for path in _BROWSER_PATHS:
        if Path(path).exists():
            return path
    for name in _BROWSER_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return None


def html_to_pdf(document: Path, target: Path) -> Path:
    """Print a local HTML file to ``target`` as PDF, using its own page size.

    Raises:
        BrowserNotFoundError: No suitable browser is installed.
        OSError: The browser did not produce a PDF.
    """
    browser = find_browser()
    if browser is None:
        raise BrowserNotFoundError("No Edge or Chrome was found")
    with tempfile.TemporaryDirectory(
        prefix="photoseder-pdf-", ignore_cleanup_errors=True
    ) as folder:
        made = Path(folder) / "album.pdf"
        command = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--disable-extensions",
            "--disable-background-networking",
            "--disable-sync",
            "--no-first-run",
            "--no-default-browser-check",
            "--no-pdf-header-footer",
            f"--user-data-dir={Path(folder) / 'profile'}",
            f"--print-to-pdf={made}",
        ]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            command.append("--no-sandbox")  # Chromium refuses to start as root without it
        try:
            subprocess.run(
                [*command, document.resolve().as_uri()],
                capture_output=True,
                timeout=_PRINT_TIMEOUT_SECONDS,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise OSError("The browser took too long to make the PDF") from exc
        if not made.is_file() or not made.read_bytes().startswith(b"%PDF"):
            raise OSError("The browser did not produce a PDF")
        with made.open("ab") as stream:
            stream.write(PDF_MARK)
        temporary = target.with_name(f".{target.name}.tmp")
        shutil.copyfile(made, temporary)
        os.replace(temporary, target)
    return target


def is_own_pdf(path: Path) -> bool:
    """Whether ``path`` is a PDF written by :func:`html_to_pdf`."""
    try:
        with path.open("rb") as stream:
            stream.seek(-len(PDF_MARK), os.SEEK_END)
            return stream.read() == PDF_MARK
    except OSError:
        return False
