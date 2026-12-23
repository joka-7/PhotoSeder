"""Smoke test of the plan tab and progress strip in the real Streamlit script."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
from streamlit.testing.v1 import AppTest

from photoseder.services.labels import album_file_name

APP = Path(__file__).resolve().parents[1] / "photoseder" / "ui" / "app.py"


def _open_app(folder: Path) -> AppTest:
    """Run the app with ``folder`` opened."""
    rng = np.random.default_rng(3)
    for index in range(8):
        pixels = (rng.random((300, 450, 3)) * 255).astype("uint8")
        Image.fromarray(pixels).save(folder / f"p{index}.jpg")
    app = AppTest.from_file(str(APP), default_timeout=120)
    app.session_state["pending_open"] = str(folder)
    app.run()
    return app


def test_plan_tab_saves_name_and_goal(tmp_path: Path) -> None:
    # Arrange
    app = _open_app(tmp_path)
    assert not app.exception
    assert len(app.tabs) == 6

    # Act
    app.text_input[0].set_value("My Album").run()
    next(b for b in app.button if b.label == "שמירת התכנון").click().run()

    # Assert
    assert not app.exception
    pipe = app.session_state["pipeline"]
    assert pipe.album_title == "My Album"
    assert pipe.album_goal is not None


def test_album_name_becomes_a_safe_file_name() -> None:
    # Arrange / Act / Assert
    assert album_file_name("טיול סתיו 2026") == "טיול_סתיו_2026.html"
    assert album_file_name("a/b:c") == "a_b_c.html"
    assert album_file_name("   ", "x.html") == "x.html"


def test_google_photos_window_opens_with_five_steps_and_links(tmp_path: Path) -> None:
    # Arrange: the welcome screen (no folder opened yet).
    app = AppTest.from_file(str(APP), default_timeout=120)
    app.run()
    assert not app.exception

    # Act
    next(b for b in app.button if b.label == "הורדת תמונות מגוגל תמונות").click().run()

    # Assert
    assert not app.exception
    assert len(app.tabs) == 5
    assert "https://takeout.google.com" in [c.value for c in app.code]
