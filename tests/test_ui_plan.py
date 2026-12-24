"""Smoke tests of the real Streamlit script."""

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
    assert len(app.tabs) == 5

    # Act
    next(i for i in app.text_input if i.label == "שם האלבום").set_value("My Album").run()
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
    addresses = [c.value for c in app.code]
    assert "https://takeout.google.com" in addresses
    assert "https://photos.google.com" in addresses


def test_suggestions_show_photos_with_remove_buttons(tmp_path: Path) -> None:
    # Arrange: 30 photos, every other one blurred, so about half are kept.
    from PIL import ImageFilter

    rng = np.random.default_rng(5)
    for index in range(30):
        pixels = (rng.random((300, 450, 3)) * 255).astype("uint8")
        image = Image.fromarray(pixels)
        if index % 2:
            image = image.filter(ImageFilter.GaussianBlur(4))
        image.save(tmp_path / f"p{index}.jpg")
    app = AppTest.from_file(str(APP), default_timeout=120)
    app.session_state["pending_open"] = str(tmp_path)
    app.run()
    kept = len(app.session_state["pipeline"].keepers())
    assert kept > 10

    # Act: ask for 8 single-photo pages, far fewer than are kept.
    plan_pages = next(s for s in app.selectbox if s.label == "מספר עמודים")
    plan_pages.set_value(8).run()
    next(s for s in app.slider if s.label == "תמונות בעמוד").set_value(1).run()
    next(b for b in app.button if b.label == "שמירת התכנון").click().run()
    next(r for r in app.radio if r.label == "איך רוצים לבחור?").set_value("quality").run()

    # Assert
    assert not app.exception
    remove_buttons = [b for b in app.button if b.label == "הסרה"]
    assert remove_buttons
    remove_buttons[0].click().run()
    assert len(app.session_state["pipeline"].keepers()) == kept - 1


def test_every_screen_draws_with_an_album_in_both_languages(tmp_path: Path) -> None:
    # Arrange
    app = _open_app(tmp_path)
    pipe = app.session_state["pipeline"]
    for photo_id in list(pipe.state.photos):
        pipe.set_selected(photo_id, True)
    pipe.generate_album()

    for language in ("he", "en"):
        # Act
        next(r for r in app.radio if r.key == "lang").set_value(language).run()

        # Assert
        assert not app.exception and not app.error


def test_presets_move_the_sliders_and_undo_takes_back_a_choice(tmp_path: Path) -> None:
    # Arrange
    app = _open_app(tmp_path)
    pipe = app.session_state["pipeline"]

    # Act
    next(r for r in app.sidebar.radio if r.label == "כמה להחמיר").set_value("strict").run()

    # Assert
    assert not app.exception
    assert pipe.state.config.blur_threshold == 160 and pipe.state.config.reject_threshold == 0.5

    # Act: reject one photo and take it back.
    kept = len(pipe.keepers())
    next(b for b in app.button if b.label == "פסילה").click().run()
    assert len(pipe.keepers()) == kept - 1
    next(b for b in app.button if b.key == "undo_edit_cull").click().run()

    # Assert
    assert not app.exception and len(pipe.keepers()) == kept


def test_moving_files_asks_first(tmp_path: Path) -> None:
    # Arrange
    app = _open_app(tmp_path)
    names = {p.name for p in tmp_path.glob("*.jpg")}

    # Act
    next(b for b in app.button if b.label == "לבצע").click().run()

    # Assert: nothing moved until the question is answered.
    assert not app.exception
    assert {p.name for p in tmp_path.glob("*.jpg")} == names
    next(b for b in app.button if b.key == "confirm_yes").click().run()
    assert not app.exception
    assert not list(tmp_path.glob("*.jpg"))


def test_nothing_kept_offers_a_way_out(tmp_path: Path) -> None:
    # Arrange: every photo is flat grey, so all are rejected.
    for index in range(6):
        Image.new("RGB", (900, 600), (90 + index * 9, 120, 120)).save(tmp_path / f"g{index}.jpg")
    app = AppTest.from_file(str(APP), default_timeout=120)
    app.session_state["pending_open"] = str(tmp_path)

    # Act
    app.run()

    # Assert
    assert any("0 מתוך 6" in w.value for w in app.warning)
    next(b for b in app.button if b.label == "להחמיר פחות").click().run()
    assert not app.exception
    assert app.session_state["pipeline"].state.config.blur_threshold == 50
