"""The Edge or Chrome already on this computer: finding it, and printing with it.

Windows always has Edge. PhotoSeder uses it to show its own window and to turn
the exported album into a PDF, which gives exactly the pages the album shows,
with real text in any language. The browser opens a local file with a throw-away
profile, so the photos stay here; the browser itself may still contact its maker.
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


def find_browsers() -> list[str]:
    """Every Chromium-based browser found here, the preferred one first."""
    found = [path for path in _BROWSER_PATHS if Path(path).exists()]
    found += [path for path in map(shutil.which, _BROWSER_NAMES) if path]
    return list(dict.fromkeys(found))


def find_browser() -> str | None:
    """Return a Chromium-based browser, or ``None`` when there is none."""
    return next(iter(find_browsers()), None)


def html_to_pdf(document: Path, target: Path) -> Path:
    """Print a local HTML file to ``target`` as PDF, using its own page size.

    When one browser fails, the next one on this computer is tried.

    Raises:
        BrowserNotFoundError: No suitable browser is installed.
        OSError: No browser produced a PDF; the message says why.
    """
    browsers = find_browsers()
    if not browsers:
        raise BrowserNotFoundError("No Edge or Chrome was found")
    problems: list[str] = []
    for browser in browsers:
        with tempfile.TemporaryDirectory(
            prefix="photoseder-pdf-", ignore_cleanup_errors=True
        ) as folder:
            made = Path(folder) / "album.pdf"
            problem = _print(browser, document, made, Path(folder) / "profile")
            if problem:
                problems.append(f"{Path(browser).stem}: {problem}")
                continue
            with made.open("ab") as stream:
                stream.write(PDF_MARK)
            temporary = target.with_name(f".{target.name}.tmp")
            shutil.copyfile(made, temporary)
            os.replace(temporary, target)
            return target
    raise OSError("The browser did not produce a PDF (" + "; ".join(problems) + ")")


def _print(browser: str, document: Path, made: Path, profile: Path) -> str:
    """Run one browser; return what went wrong, or an empty string."""
    command = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--disable-extensions",
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-sync",
        "--no-first-run",
        "--no-default-browser-check",
        "--no-pdf-header-footer",
        f"--user-data-dir={profile}",
        f"--print-to-pdf={made}",
    ]
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        command.append("--no-sandbox")  # Chromium refuses to start as root without it
    try:
        done = subprocess.run(
            [*command, document.resolve().as_uri()],
            capture_output=True,
            timeout=_PRINT_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "took too long"
    except OSError as exc:
        return str(exc)
    if made.is_file() and made.read_bytes()[:4] == b"%PDF":
        return ""
    output = done.stderr.decode("utf-8", errors="replace").strip()
    return f"exit code {done.returncode} {output[-600:]}".strip()


def is_own_pdf(path: Path) -> bool:
    """Whether ``path`` is a PDF written by :func:`html_to_pdf`."""
    try:
        with path.open("rb") as stream:
            stream.seek(-len(PDF_MARK), os.SEEK_END)
            return stream.read() == PDF_MARK
    except OSError:
        return False
