"""Smoke tests of the real Streamlit script."""

from __future__ import annotations

import html
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest

from photoseder.domain.enums import FileActionMode, OrganizationStrategy
from photoseder.services.labels import album_file_name
from photoseder.ui.i18n import EN, HE

LANGUAGE_TEXTS = {"he": HE, "en": EN}
APP = Path(__file__).resolve().parents[1] / "photoseder" / "ui" / "app.py"


def _open_app(folder: Path, language: str = "he", **start: str) -> AppTest:
    """Run the app with ``folder`` opened; ``start`` is put in the session first."""
    rng = np.random.default_rng(3)
    for index in range(8):
        pixels = (rng.random((300, 450, 3)) * 255).astype("uint8")
        Image.fromarray(pixels).save(folder / f"p{index}.jpg")
    app = AppTest.from_file(str(APP), default_timeout=120)
    app.session_state["pending_open"] = str(folder)
    app.session_state["lang"] = language
    for key, value in start.items():
        app.session_state[key] = value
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


def _open_tab(app: AppTest, tab: str) -> None:
    app.session_state["tabs:he"] = HE[tab]
    app.run()


def test_moving_files_asks_first(tmp_path: Path) -> None:
    # Arrange
    app = _open_app(tmp_path)
    names = {p.name for p in tmp_path.glob("*.jpg")}
    _open_tab(app, "tab_organize")

    # Act
    app.button(key="task_day").click().run()
    app.button(key="files_go").click().run()

    # Assert: nothing moved until the question is answered.
    assert not app.exception
    assert {p.name for p in tmp_path.glob("*.jpg")} == names
    app.button(key="confirm_yes").click().run()
    assert not app.exception
    assert not list(tmp_path.glob("*.jpg"))
    assert any("הועברו" in message.value for message in app.success)

    # And one button takes it back.
    app.button(key="undo_files").click().run()
    assert not app.exception
    assert {p.name for p in tmp_path.glob("*.jpg")} == names


def test_a_move_that_was_cut_short_can_be_finished(tmp_path: Path) -> None:
    # Arrange: the user stops after two files.
    app = _open_app(tmp_path)
    pipe = app.session_state["pipeline"]
    done: list[int] = []
    pipe.execute_organization(
        OrganizationStrategy.BY_DAY,
        FileActionMode.MOVE,
        progress=lambda n, total, name: done.append(n),
        stop=lambda: len(done) == 2,
    )
    left = len(list(tmp_path.glob("*.jpg")))
    assert left

    # Act: every tab offers to finish.
    app.run()
    app.button(key="cut_resume").click().run()

    # Assert
    assert not app.exception
    assert not list(tmp_path.glob("*.jpg"))
    assert not [b for b in app.button if b.key == "cut_resume"]


@pytest.mark.parametrize("language", ["he", "en"])
def test_every_tab_explains_itself_and_every_task_opens(tmp_path: Path, language: str) -> None:
    texts = LANGUAGE_TEXTS[language]

    def explained(tab: str, name: str, **start: str) -> None:
        app = _open_app(tmp_path, language, open_tab=tab, **start)
        assert not app.exception, (tab, start)
        assert any(html.escape(texts[f"help_{name}_t"]) in m.value for m in app.markdown), tab

    explained("tab_cull", "cull")
    explained("tab_album", "album")
    explained("tab_studio", "studio")
    explained("tab_organize", "organize")
    for task in ("day", "cull", "names", "more"):
        explained("tab_organize", "organize", file_task=task)


def test_the_hint_is_about_the_open_tab(tmp_path: Path) -> None:
    app = _open_app(tmp_path)

    assert any(m.value == HE["hint_cull"] for m in app.markdown)
    _open_tab(app, "tab_album")
    assert any(m.value == HE["hint_name"] for m in app.markdown)
    assert not any(m.value == HE["hint_cull"] for m in app.markdown)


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
