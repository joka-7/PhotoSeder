"""The guide: step cards with small drawings, the opening tour and the questions.

Only plain data and HTML live here; the screens that use them are in ``app.py``.
The drawings are inline SVG in the colours of the logo, so nothing is loaded.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from enum import StrEnum
from html import escape
from pathlib import Path

from photoseder.services.face_models import user_model_dir

_NAVY, _BLUE, _SKY, _AMBER, _PALE = "#14213d", "#1f6fb5", "#56b4e0", "#f0a020", "#e6f0f8"
_LINE = f'stroke="{_NAVY}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"'


def _photo(x: int, y: int, w: int = 26, h: int = 20, fill: str = _SKY) -> str:
    """A small framed landscape."""
    hill = f"M{x + 3} {y + h - 3}l{w * 0.3:.0f} -{h * 0.45:.0f} {w * 0.45:.0f} {h * 0.45:.0f}z"
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="3" fill="{fill}" {_LINE}/>'
        f'<path d="{hill}" fill="{_BLUE}"/>'
        f'<circle cx="{x + w - 7}" cy="{y + 7}" r="3" fill="{_AMBER}"/>'
    )


def _star(x: int, y: int, scale: float = 1.0) -> str:
    """A five-pointed star centred near ``(x, y)``."""
    return (
        f'<path transform="translate({x} {y}) scale({scale})" fill="{_AMBER}" {_LINE} '
        'd="M0 -10 3 -3 10 -3 4 2 6 9 0 5 -6 9 -4 2 -10 -3 -3 -3z"/>'
    )


_DRAWINGS = {
    "open": (
        f'<path d="M22 22h28l7 8h41v44H22z" fill="{_BLUE}" {_LINE}/>'
        f"{_photo(34, 16)}{_photo(62, 20)}"
        f'<path d="M16 40h88l-8 36H24z" fill="{_SKY}" {_LINE}/>'
    ),
    "cull": (
        f"{_photo(14, 24, 40, 32)}{_photo(66, 24, 40, 32, '#c9d3dc')}"
        f'<circle cx="34" cy="64" r="11" fill="#2f9e6b" {_LINE}/>'
        '<path d="M29 64l4 4 7-8" fill="none" stroke="#fff" stroke-width="3"/>'
        f'<circle cx="86" cy="64" r="11" fill="#d1493f" {_LINE}/>'
        '<path d="M82 60l8 8m0-8l-8 8" stroke="#fff" stroke-width="3"/>'
    ),
    "plan": (
        f'<rect x="26" y="12" width="68" height="64" rx="6" fill="#fff" {_LINE}/>'
        f'<rect x="34" y="20" width="24" height="20" rx="2" fill="{_SKY}"/>'
        f'<rect x="62" y="20" width="24" height="20" rx="2" fill="{_BLUE}"/>'
        f'<rect x="34" y="45" width="52" height="22" rx="2" fill="{_PALE}"/>'
        f'<path d="M78 74l22-26 8 7-22 26-10 3z" fill="{_AMBER}" {_LINE}/>'
    ),
    "fit": (
        f"{_photo(10, 14)}{_photo(18, 24)}{_photo(10, 46)}{_photo(18, 56)}"
        f'<path d="M54 44h16m-6-7l7 7-7 7" fill="none" {_LINE}/>'
        f"{_photo(80, 34, 30, 24)}{_star(95, 24, 0.9)}"
    ),
    "build": (
        f'<path d="M60 22q-22-12-46-4v52q24-8 46 4q22-12 46-4V18q-24-8-46 4z" fill="#fff" {_LINE}/>'
        f'<path d="M60 22v52" {_LINE}/>'
        f"{_photo(21, 28, 30, 30)}{_photo(68, 26, 14, 14)}{_photo(86, 26, 14, 14)}"
        f"{_photo(68, 45, 32, 15)}"
    ),
    "export": (
        f'<path d="M34 8h36l18 18v52H34z" fill="#fff" {_LINE}/>'
        f'<path d="M70 8v18h18z" fill="{_SKY}" {_LINE}/>{_photo(43, 32, 36, 24)}'
        f'<circle cx="88" cy="68" r="14" fill="{_AMBER}" {_LINE}/>'
        f'<path d="M88 60v14m-6-6l6 6 6-6" fill="none" {_LINE}/>'
    ),
    "strip": (
        f'<rect x="8" y="30" width="104" height="28" rx="14" fill="{_PALE}" {_LINE}/>'
        f'<circle cx="28" cy="44" r="8" fill="#2f9e6b"/><circle cx="50" cy="44" r="8" '
        f'fill="#2f9e6b"/><circle cx="72" cy="44" r="8" fill="{_AMBER}"/>'
        f'<circle cx="94" cy="44" r="7" fill="#fff" {_LINE}/>'
        '<path d="M24 44l3 3 5-6M46 44l3 3 5-6" fill="none" stroke="#fff" stroke-width="2.5"/>'
    ),
}


def drawing_uri(name: str) -> str:
    """One of the drawings as a data URI."""
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 88">{_DRAWINGS[name]}</svg>'
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode("ascii")


class StepState(StrEnum):
    """Where the user stands with a step."""

    DONE = "done"
    NOW = "now"
    LATER = "later"


@dataclass(frozen=True, slots=True)
class GuideStep:
    """One card of the guide.

    Attributes:
        name: Drawing and text key (``guide_<name>_t`` / ``_d``).
        tab: Text key of the tab where the step is done.
        done: Whether the user has finished it.
        fact: The user's own numbers for this step, already translated.
    """

    name: str
    tab: str
    done: bool = False
    fact: str = ""


STEP_NAMES = ("open", "cull", "plan", "fit", "build", "export")
TOUR_SLIDES = ("open", "strip", "cull", "fit", "export")


def step_states(steps: list[GuideStep]) -> list[StepState]:
    """``NOW`` for the first unfinished step; the others are done or still to come."""
    first = next((i for i, step in enumerate(steps) if not step.done), len(steps))
    return [
        StepState.DONE if step.done else StepState.NOW if index == first else StepState.LATER
        for index, step in enumerate(steps)
    ]


def card_html(
    number: int, name: str, title: str, text: str, badge: str = "", fact: str = ""
) -> str:
    """The drawing, title, text and numbers of one step."""
    badge_html = f'<span class="ps-g-badge">{escape(badge)}</span>' if badge else ""
    fact_html = f'<div class="ps-g-fact{"" if fact else " none"}">{escape(fact) or "&nbsp;"}</div>'
    return (
        f'<div class="ps-g-card"><div class="ps-g-art"><img src="{drawing_uri(name)}" alt="">'
        f'{badge_html}</div><div class="ps-g-title"><span class="ps-g-num">{number}</span>'
        f'{escape(title)}</div><div class="ps-g-text">{escape(text)}</div>{fact_html}</div>'
    )


def help_html(name: str, title: str, status: str, text: str, steps: list[str]) -> str:
    """The explanation on top of a tab: a drawing, what the tab is for, and what to do."""
    items = "".join(
        f'<li><span class="ps-g-num">{number}</span><span>{escape(step)}</span></li>'
        for number, step in enumerate(steps, start=1)
    )
    return (
        f'<div class="ps-help"><img src="{drawing_uri(name)}" alt=""><div>'
        f"<h3>{escape(title)} <em>{escape(status)}</em></h3>"
        f"<p>{escape(text)}</p><ol>{items}</ol></div></div>"
    )


def slide_html(name: str, title: str, text: str, index: int, count: int) -> str:
    """One slide of the opening tour, with dots that show how far along it is."""
    dots = "".join(f'<i class="{"on" if n == index else ""}"></i>' for n in range(count))
    return (
        f'<div class="ps-tour"><img src="{drawing_uri(name)}" alt="">'
        f"<h3>{escape(title)}</h3><p>{escape(text)}</p>"
        f'<div class="ps-dots">{dots}</div></div>'
    )


def questions(guide: str, search: str = "") -> list[tuple[str, str]]:
    """Split the guide text at its headings and keep the parts that hold ``search``.

    Args:
        guide: Markdown with ``### `` headings.
        search: Words that must all appear in the heading or the text.

    Returns:
        ``(heading, text)`` pairs.
    """
    parts = [part.partition("\n") for part in guide.split("### ")[1:]]
    words = search.casefold().split()
    return [
        (heading.strip(), body.strip())
        for heading, _, body in parts
        if all(word in f"{heading} {body}".casefold() for word in words)
    ]


def _tour_marker() -> Path:
    """The file that says the opening tour was seen on this computer."""
    return user_model_dir().parent / "tour_seen"


def tour_seen() -> bool:
    """Whether the opening tour was already shown on this computer."""
    return _tour_marker().is_file()


def remember_tour() -> None:
    """Do not open the tour by itself again. A read-only disk is no reason to fail."""
    try:
        _tour_marker().parent.mkdir(parents=True, exist_ok=True)
        _tour_marker().touch()
    except OSError:
        pass
