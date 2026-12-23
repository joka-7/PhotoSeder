"""Smoke test of the plan tab and progress strip in the real Streamlit script."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
from streamlit.testing.v1 import AppTest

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
