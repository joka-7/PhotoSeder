"""Human-readable, translatable labels for event titles and dates.

Event titles are stored (and used as folder names) in a stable English form,
``YYYY-MM-DD_Morning``. This module turns them into text for the screen or the
printed album in the user's language, without changing the stored identifier.
"""

from __future__ import annotations

import re
from datetime import date, datetime

_DAY_PARTS = {
    "he": {"Morning": "בוקר", "Afternoon": "צהריים", "Evening": "ערב", "Night": "לילה"},
    "en": {"Morning": "Morning", "Afternoon": "Afternoon", "Evening": "Evening", "Night": "Night"},
}

_HEBREW_MONTHS = (
    "ינואר",
    "פברואר",
    "מרץ",
    "אפריל",
    "מאי",
    "יוני",
    "יולי",
    "אוגוסט",
    "ספטמבר",
    "אוקטובר",
    "נובמבר",
    "דצמבר",
)
_ENGLISH_MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def event_label(title: str, language: str) -> str:
    """Translate ``2026-06-01_Morning`` (optionally ``_2``) for display.

    Titles that do not follow the pattern are returned unchanged.
    """
    parts = title.split("_")
    if len(parts) < 2 or parts[1] not in _DAY_PARTS["en"]:
        return title
    names = _DAY_PARTS.get(language, _DAY_PARTS["en"])
    label = f"{parts[0]} · {names[parts[1]]}"
    if len(parts) > 2 and parts[2].isdigit():
        label += f" ({parts[2]})"
    return label


def month_name(month: int, language: str) -> str:
    """Name of month ``1``-``12``."""
    months = _HEBREW_MONTHS if language == "he" else _ENGLISH_MONTHS
    return months[month - 1]


_HEBREW_WEEKDAYS = ("שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון")
_ENGLISH_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def day_label(day: date, language: str) -> str:
    """A day with its weekday for the screen, such as ``Thu 15 October 2026``."""
    moment = datetime(day.year, day.month, day.day)
    if language == "he":
        return f"יום {_HEBREW_WEEKDAYS[day.weekday()]}, {format_date(moment, language)}"
    return f"{_ENGLISH_WEEKDAYS[day.weekday()]} {format_date(moment, language)}"


def format_date(moment: datetime, language: str) -> str:
    """Format a date such as ``15 October 2026`` / ``15 באוקטובר 2026``."""
    if language == "he":
        return f"{moment.day} ב{month_name(moment.month, 'he')} {moment.year}"
    return f"{moment.day} {month_name(moment.month, 'en')} {moment.year}"


def album_file_name(title: str, default: str = "PhotoSeder_Album.html") -> str:
    """A file system safe ``.html`` name made from an album's title.

    Letters of any language are kept; everything else becomes ``_``. A title
    with nothing usable gives ``default``.
    """
    stem = re.sub(r"[^\w.-]+", "_", title.strip(), flags=re.UNICODE).strip("._")
    return f"{stem}.html" if stem else default
