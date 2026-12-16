"""Open PhotoSeder like a desktop program: its own window, no address bar.

Starts the local Streamlit server on a free port, opens it in an app-style
browser window (Edge or Chrome, which Windows already has), and shuts the
server down when that window is closed. Nothing leaves the machine.
"""

from __future__ import annotations

import shutil
import socket
import subprocess
import sys
import tempfile
import time
import webbrowser
from pathlib import Path
from urllib.request import urlopen

APP = Path(__file__).parent / "ui" / "app.py"

_BROWSER_PATHS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
)
_BROWSER_NAMES = ("msedge", "microsoft-edge", "google-chrome", "chromium", "chrome")


def find_browser() -> str | None:
    """Return a Chromium-based browser that can open an app-style window."""
    for path in _BROWSER_PATHS:
        if Path(path).exists():
            return path
    for name in _BROWSER_NAMES:
        found = shutil.which(name)
        if found:
            return found
    return None


def free_port() -> int:
    """Return a port nobody is listening on."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_until_up(port: int, timeout: float = 60.0) -> bool:
    """Wait for the server to answer."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urlopen(f"http://localhost:{port}/_stcore/health", timeout=1):
                return True
        except OSError:
            time.sleep(0.4)
    return False


def main() -> None:
    """Start the server, show the window, stop everything when it closes."""
    port = free_port()
    server = subprocess.Popen(
        [
            sys.executable, "-m", "streamlit", "run", str(APP),
            "--server.headless", "true", "--server.port", str(port),
            "--browser.gatherUsageStats", "false",
        ]
    )
    try:
        if not wait_until_up(port):
            print("PhotoSeder did not start.", file=sys.stderr)
            return
        url = f"http://localhost:{port}"
        browser = find_browser()
        if browser is None:
            webbrowser.open(url)
            print(f"PhotoSeder is open at {url}. Press Ctrl+C here to stop it.")
            server.wait()
            return
        # A separate profile makes the browser a process of its own, so we can
        # tell when the window is closed.
        profile = tempfile.mkdtemp(prefix="photoseder-window-")
        window = subprocess.Popen(
            [browser, f"--app={url}", f"--user-data-dir={profile}", "--window-size=1400,900"]
        )
        window.wait()
        shutil.rmtree(profile, ignore_errors=True)
    except KeyboardInterrupt:
        pass
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
