"""Open PhotoSeder like a desktop program: its own window, no address bar.

Starts the local Streamlit server on a free port and shows it in a native
window (pywebview, in the packaged Windows program), or failing that in an
app-style Edge/Chrome window. Closing the window stops the server. Nothing
leaves the machine.

Flags (used by the packaged program and its build checks):
  --serve PORT        run only the server (internal)
  --pick-folder TITLE show the folder dialog and print the choice (internal)
  --no-window         start the server without any window (build smoke test)
  --self-test         exit 0 when a native window can be created
  --port PORT         use this port
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import webbrowser
from pathlib import Path
from urllib.request import urlopen

from photoseder.services.browser import find_browser

FROZEN = bool(getattr(sys, "frozen", False))
BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent.parent))
APP = BASE / "ui_script" / "app.py" if FROZEN else Path(__file__).parent / "ui" / "app.py"

#: The same look as ``.streamlit/config.toml``. Streamlit finds that file only when
#: it is started from the repository folder, so the settings are passed along.
STREAMLIT_OPTIONS = {
    "browser.gatherUsageStats": "false",
    "client.toolbarMode": "minimal",
    "server.maxUploadSize": "1",
    "theme.base": "light",
    "theme.primaryColor": "#2f6f5e",
    "theme.backgroundColor": "#f4f7f6",
    "theme.secondaryBackgroundColor": "#e8efec",
    "theme.textColor": "#1f2937",
}


def free_port() -> int:
    """Return a port nobody is listening on."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_until_up(port: int, timeout: float = 90.0) -> bool:
    """Wait for the server to answer."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urlopen(f"http://127.0.0.1:{port}/_stcore/health", timeout=1):
                return True
        except OSError:
            time.sleep(0.4)
    return False


def serve(port: int) -> None:
    """Run the Streamlit server in this process (blocks)."""
    os.environ.setdefault("STREAMLIT_GLOBAL_DEVELOPMENT_MODE", "false")
    if FROZEN:
        os.chdir(BASE)  # where the bundled .streamlit/config.toml lives
    from streamlit.web import cli

    sys.argv = [
        "streamlit",
        "run",
        str(APP),
        "--server.headless",
        "true",
        "--server.address",
        "127.0.0.1",
        "--server.port",
        str(port),
        "--server.fileWatcherType",
        "none",
        *(part for name, value in STREAMLIT_OPTIONS.items() for part in (f"--{name}", value)),
    ]
    cli.main()


def _server_command(port: int) -> list[str]:
    base = [sys.executable] if FROZEN else [sys.executable, "-m", "photoseder.launcher"]
    return [*base, "--serve", str(port)]


def open_native_window(url: str) -> bool:
    """Show the app in a native window. False when that is not possible."""
    try:
        import webview
    except Exception:
        return False
    try:
        webview.create_window("PhotoSeder", url, width=1400, height=900, min_size=(900, 600))
        webview.start()  # blocks until the window is closed
    except Exception:
        return False
    return True


def open_browser_window(url: str) -> bool:
    """Show the app in an app-style Edge/Chrome window; blocks until it is closed."""
    browser = find_browser()
    if browser is None:
        return False
    # A separate profile makes the browser a process of its own, so we can
    # tell when the window is closed.
    profile = tempfile.mkdtemp(prefix="photoseder-window-")
    try:
        subprocess.Popen(
            [browser, f"--app={url}", f"--user-data-dir={profile}", "--window-size=1400,900"]
        ).wait()
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    return True


def self_test() -> int:
    """Exit code 0 when the native window libraries are present."""
    try:
        import pi_heif  # noqa: F401
        import webview  # noqa: F401
    except Exception:
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    """Start the server, show the window, stop everything when it closes."""
    parser = argparse.ArgumentParser(prog="photoseder")
    parser.add_argument("--serve", type=int)
    parser.add_argument("--pick-folder", metavar="TITLE")
    parser.add_argument("--no-window", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--port", type=int)
    args = parser.parse_args(argv)

    if args.pick_folder is not None:
        from photoseder.services.folder_picker import emit, show_dialog

        emit(show_dialog(args.pick_folder))
        return 0
    if args.serve:
        serve(args.serve)
        return 0
    if args.self_test:
        return self_test()

    port = args.port or free_port()
    server = subprocess.Popen(_server_command(port))
    try:
        if not wait_until_up(port):
            print("PhotoSeder did not start.", file=sys.stderr)
            return 1
        url = f"http://127.0.0.1:{port}"
        if args.no_window:
            server.wait()
        elif not (open_native_window(url) or open_browser_window(url)):
            webbrowser.open(url)
            print(f"PhotoSeder is open at {url}. Press Ctrl+C here to stop it.")
            server.wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
