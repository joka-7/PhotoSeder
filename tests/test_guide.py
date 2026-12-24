"""The guide: step cards, moving between tabs, the opening tour and the questions."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from streamlit.testing.v1 import AppTest

from photoseder.ui import guide
from photoseder.ui.i18n import EN, HE

APP = Path(guide.__file__).with_name("app.py")


def _app(folder: Path | None = None, **state: object) -> AppTest:
    app = AppTest.from_file(str(APP), default_timeout=120)
    if folder is not None:
        rng = np.random.default_rng(3)
        for index in range(6):
            pixels = (rng.random((300, 450, 3)) * 255).astype("uint8")
            Image.fromarray(pixels).save(folder / f"p{index}.jpg")
        app.session_state["pending_open"] = str(folder)
    for key, value in state.items():
        app.session_state[key] = value
    app.run()
    assert not app.exception
    return app


def _text(app: AppTest) -> str:
    return "\n".join(m.value for m in app.markdown)


def test_only_the_first_open_step_is_the_current_one() -> None:
    steps = [
        guide.GuideStep("open", "t", done=True),
        guide.GuideStep("cull", "t"),
        guide.GuideStep("plan", "t", done=True),
        guide.GuideStep("fit", "t"),
    ]
    assert [str(s) for s in guide.step_states(steps)] == ["done", "now", "done", "later"]


@pytest.mark.parametrize("texts", [EN, HE])
def test_every_card_and_slide_has_a_drawing_and_a_text(texts: dict[str, str]) -> None:
    for name in guide.STEP_NAMES:
        assert guide.drawing_uri(name)
        assert texts[f"guide_{name}_t"] and texts[f"guide_{name}_d"]
    for name in guide.TOUR_SLIDES:
        assert guide.drawing_uri(name)
        assert texts[f"tour_{name}_t"] and texts[f"tour_{name}_d"]


def test_questions_can_be_searched() -> None:
    everything = guide.questions(HE["guide"])
    assert len(everything) == len(guide.questions(EN["guide"])) > 8
    found = guide.questions(HE["guide"], "ווטסאפ")
    assert len(found) == 1 and "ווטסאפ" in found[0][1]
    assert guide.questions(HE["guide"], "אבגדהוז") == []


def test_buttons_open_the_right_tab_and_the_language_keeps_it(tmp_path: Path) -> None:
    # Arrange
    app = _app(tmp_path)

    # Act: from the guide, then from the strip.
    app.button(key="guide_go_export").click().run()
    studio = app.session_state["open_tab"]
    app.button(key="ps_next_go").click().run()

    # Assert
    assert studio == "tab_studio"
    before = app.session_state["open_tab"]
    assert before in ("tab_cull", "tab_album")
    app.button(key="guide_go_fit").click().run()
    next(r for r in app.radio if r.key == "lang").set_value("en").run()
    assert not app.exception
    assert app.session_state["open_tab"] == "tab_album"


def test_cards_show_the_users_own_numbers(tmp_path: Path) -> None:
    app = _app(tmp_path)
    pipe = app.session_state["pipeline"]
    pipe.set_album_goal(60, 5)
    app.run()
    assert HE["fact_open"].format(n=6) in _text(app)
    assert HE["fact_fit"].format(kept=len(pipe.keepers()), target=300) in _text(app)


def test_the_tour_opens_once_and_can_be_opened_again(own_data_folder: Path) -> None:
    # The very first start shows it; stepping through it and finishing closes it.
    app = _app()
    assert HE["tour_open_t"] in _text(app)
    for _ in range(len(guide.TOUR_SLIDES) - 1):
        app.button(key="tour_next").click().run()
    assert HE["tour_export_t"] in _text(app)
    app.button(key="tour_done").click().run()
    assert HE["tour_export_t"] not in _text(app)

    # The next start does not show it, but the button does.
    again = _app()
    assert HE["tour_open_t"] not in _text(again)
    again.button(key="tour_open_btn").click().run()
    assert HE["tour_open_t"] in _text(again)
    again.button(key="tour_skip").click().run()
    assert HE["tour_open_t"] not in _text(again)


def test_a_folder_that_cannot_be_written_does_not_stop_the_tour(
    monkeypatch, tmp_path: Path
) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x")
    monkeypatch.setenv("LOCALAPPDATA", str(blocker))
    guide.remember_tour()
    assert not guide.tour_seen()
