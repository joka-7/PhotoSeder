"""Look and feel: one stylesheet and the small HTML pieces the screens share.

Streamlit's own theme is set in ``.streamlit/config.toml``; this module adds
what the theme cannot do (cards, tiles, status pills, the header). Everything
is plain CSS and HTML; nothing is loaded from the network, and the font is the
operating system's own, which already has Hebrew.
"""

from __future__ import annotations

import base64
from functools import lru_cache
from html import escape
from pathlib import Path

LOGO_PATH = Path(__file__).with_name("logo.png")

BASE_CSS = """
<style>
:root {
  --ps-brand: #2f6f5e; --ps-brand-dark: #245749; --ps-brand-soft: #e3efeb;
  --ps-ink: #1f2937; --ps-muted: #5b6472; --ps-line: #e3e8e6; --ps-card: #ffffff;
  --ps-ok: #1d7a4f; --ps-ok-bg: #e4f4ec; --ps-bad: #c0392b; --ps-bad-bg: #fbe9e7;
  --ps-warn: #9a4408; --ps-warn-bg: #fdf0dc; --ps-gold: #b7791f; --ps-blue: #2b6cb0;
}
html, body, .stApp, [data-testid="stSidebar"] button, input, textarea {
  font-family: "Segoe UI", system-ui, -apple-system, "Noto Sans Hebrew", "Arial Hebrew",
    Arial, sans-serif;
}
.stApp { color: var(--ps-ink); }
[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 2.4rem; padding-bottom: 4rem; max-width: 1320px; }

/* sidebar */
[data-testid="stSidebar"] { background: var(--ps-card);
  border-inline-end: 1px solid var(--ps-line); }
[data-testid="stSidebar"] h1 { font-size: 1.5rem; font-weight: 800; letter-spacing: -.01em; }
[data-testid="stSidebar"] h3 { font-size: 1.05rem; font-weight: 700; margin-top: .6rem; }
[data-testid="stSidebar"] [data-testid="stForm"] {
  border: 1px solid var(--ps-line); border-radius: 14px; background: #fbfcfc; }

/* headings */
h1, h2, h3 { letter-spacing: -.01em; }
h2, [data-testid="stHeadingWithActionElements"] h3 { font-weight: 700; }
h5 { font-size: .8rem !important; font-weight: 700 !important; letter-spacing: .06em;
  text-transform: uppercase; color: var(--ps-muted); margin: .4rem 0 .2rem !important; }

/* hero */
.ps-hero { display: flex; align-items: center; gap: 16px; flex-wrap: wrap;
  padding: 18px 22px; margin-bottom: 18px; border-radius: 18px; color: #fff;
  background: linear-gradient(120deg, var(--ps-brand-dark), var(--ps-brand) 60%, #4b9a84);
  box-shadow: 0 6px 18px rgba(36, 87, 73, .25); }
.ps-logo { background: #fff; border-radius: 14px; padding: 6px; line-height: 0; }
.ps-logo img { width: 60px; height: 60px; }
.ps-title { font-size: 1.9rem; font-weight: 800; line-height: 1.1; letter-spacing: -.02em; }
.ps-sub { opacity: .88; font-size: .95rem; margin-top: 2px; }
.ps-chip { margin-inline-start: auto; background: rgba(255,255,255,.16); border-radius: 999px;
  padding: 6px 14px; font-size: .82rem; direction: ltr; unicode-bidi: embed;
  max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

/* page headings: calmer than Streamlit's defaults */
[data-testid="stMainBlockContainer"] h2 { font-size: 1.45rem; margin-top: .6rem; }
[data-testid="stMainBlockContainer"] h3 { font-size: 1.15rem; }
[data-testid="stSliderTickBar"], [data-testid="stSliderTickBarMin"],
[data-testid="stSliderTickBarMax"] { direction: ltr; }

/* tabs */
[data-baseweb="tab-list"] { gap: 4px; border-bottom: 1px solid var(--ps-line); }
button[data-baseweb="tab"] { height: 46px; padding: 0 16px; border-radius: 10px 10px 0 0;
  font-weight: 600; }
button[data-baseweb="tab"] p { font-size: 1rem; }
button[data-baseweb="tab"]:hover { background: var(--ps-brand-soft); }
button[data-baseweb="tab"][aria-selected="true"] { color: var(--ps-brand); }

/* cards: every bordered container (statistics panels, gallery cards) */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {
  border-radius: 16px; }
div[data-testid="stVerticalBlockBorderWrapper"][class*="st-emotion"] { border-radius: 16px; }
[data-testid="stVerticalBlock"] > [data-testid="stVerticalBlockBorderWrapper"] {
  background: var(--ps-card); border: 1px solid var(--ps-line); border-radius: 16px;
  box-shadow: 0 1px 3px rgba(16, 24, 40, .05); transition: box-shadow .15s, transform .15s; }
[data-testid="stVerticalBlock"] > [data-testid="stVerticalBlockBorderWrapper"]:hover {
  box-shadow: 0 6px 18px rgba(16, 24, 40, .10); }

/* statistic tiles */
.ps-kpis { display: grid; grid-template-columns: repeat(var(--cols, 4), 1fr);
  gap: 12px; margin: 6px 0 12px; }
@media (max-width: 900px) { .ps-kpis { grid-template-columns: repeat(2, 1fr); } }
.ps-kpi { background: var(--ps-card); border: 1px solid var(--ps-line); border-radius: 16px;
  padding: 14px 16px 12px; border-top: 4px solid var(--ps-line);
  box-shadow: 0 1px 3px rgba(16, 24, 40, .05); cursor: help; }
.ps-kpi-v { font-size: 2rem; font-weight: 800; line-height: 1.1; }
.ps-kpi-l { font-size: .85rem; color: var(--ps-muted); margin-top: 4px; font-weight: 600; }
.ps-kpi.ok { border-top-color: var(--ps-ok); } .ps-kpi.ok .ps-kpi-v { color: var(--ps-ok); }
.ps-kpi.bad { border-top-color: var(--ps-bad); } .ps-kpi.bad .ps-kpi-v { color: var(--ps-bad); }
.ps-kpi.gold { border-top-color: #e0a526; } .ps-kpi.gold .ps-kpi-v { color: var(--ps-gold); }
.ps-kpi.blue { border-top-color: var(--ps-blue); } .ps-kpi.blue .ps-kpi-v { color: var(--ps-blue); }
.ps-kpi.warn { border-top-color: #e08a1e; } .ps-kpi.warn .ps-kpi-v { color: var(--ps-warn); }

[data-testid="stMetric"] { background: transparent; padding: 2px 0; }
[data-testid="stMetricValue"] { font-weight: 800; color: var(--ps-brand-dark); font-size: 1.7rem; }
[data-testid="stMetricLabel"] { color: var(--ps-muted); font-weight: 600; }

/* pills */
.ps-pill { display: inline-block; padding: 3px 11px; border-radius: 999px; font-size: .78rem;
  font-weight: 700; line-height: 1.5; }
.ps-pill.ok { background: var(--ps-ok-bg); color: var(--ps-ok); }
.ps-pill.bad { background: var(--ps-bad-bg); color: var(--ps-bad); }
.ps-pill.warn { background: var(--ps-warn-bg); color: var(--ps-warn); }
.ps-pill.todo { background: transparent; color: var(--ps-muted);
  box-shadow: inset 0 0 0 1px #b9c2be; }
/* short messages: at the bottom, so they never cover the header */
[data-testid="stToastContainer"] { top: auto !important; bottom: 24px !important; }
.ps-name { font-weight: 700; font-size: .92rem; margin: 6px 0 2px; word-break: break-all; }
.ps-meta { color: var(--ps-muted); font-size: .8rem; line-height: 1.5; margin: 2px 0 6px; }

/* controls */
.stButton > button, .stDownloadButton > button { border-radius: 10px; font-weight: 600;
  border: 1px solid var(--ps-line); transition: all .12s; }
.stButton > button:hover { border-color: var(--ps-brand); color: var(--ps-brand); }
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
  background: var(--ps-brand); color: #fff; border-color: var(--ps-brand);
  box-shadow: 0 2px 8px rgba(47, 111, 94, .30); }
.stButton > button[kind="primary"]:hover { background: var(--ps-brand-dark); color: #fff; }
[data-baseweb="select"] > div, .stNumberInput input, .stTextInput input { border-radius: 10px; }
[data-testid="stAlert"] { border-radius: 14px; border: none; }
[data-testid="stExpander"] { border-radius: 14px; border: 1px solid var(--ps-line);
  background: var(--ps-card); }
[data-testid="stDataFrame"] { border-radius: 12px; overflow: hidden;
  border: 1px solid var(--ps-line); }
[data-testid="stImage"] img { border-radius: 10px; }
hr { border-color: var(--ps-line) !important; margin: 1.4rem 0 !important; }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {
  color: var(--ps-muted); opacity: 1; }
.ps-intro { background: var(--ps-brand-soft); border-radius: 14px; padding: 12px 16px;
  color: #1f3b33; font-size: .92rem; line-height: 1.6; margin-bottom: 14px; }
.ps-steps { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 14px; margin: 18px 0; }
.ps-step { background: var(--ps-card); border: 1px solid var(--ps-line); border-radius: 16px;
  padding: 16px 18px; box-shadow: 0 1px 3px rgba(16, 24, 40, .05); }
.ps-step b { display: block; margin-bottom: 4px; color: var(--ps-brand-dark); }
.ps-step span { color: var(--ps-muted); font-size: .9rem; line-height: 1.5; }
.ps-num { display: inline-flex; width: 28px; height: 28px; border-radius: 50%;
  align-items: center; justify-content: center; background: var(--ps-brand); color: #fff;
  font-weight: 800; margin-bottom: 8px; }
</style>
"""


@lru_cache(maxsize=1)
def _logo_data() -> str:
    """The logo as a data URI, so the page needs no extra request."""
    return "data:image/png;base64," + base64.b64encode(LOGO_PATH.read_bytes()).decode("ascii")


def hero_html(subtitle: str, folder: str | None = None) -> str:
    """The green header with the app name, a subtitle and the open folder."""
    path = escape(folder or "")
    chip = f'<div class="ps-chip" title="{path}">📁 {path}</div>' if folder else ""
    return (
        f'<div class="ps-hero"><div class="ps-logo"><img src="{_logo_data()}" alt=""></div>'
        '<div><div class="ps-title">PhotoSeder</div>'
        f'<div class="ps-sub">{escape(subtitle)}</div></div>{chip}</div>'
    )


def kpi_html(tiles: list[tuple[str, object, str, str]], columns: int = 4) -> str:
    """A row of statistic tiles: ``(label, value, tone, tooltip)`` each."""
    cells = "".join(
        f'<div class="ps-kpi {tone}" title="{escape(tip)}">'
        f'<div class="ps-kpi-v">{escape(str(value))}</div>'
        f'<div class="ps-kpi-l">{escape(label)}</div></div>'
        for label, value, tone, tip in tiles
    )
    return f'<div class="ps-kpis" style="--cols:{columns}">{cells}</div>'


def pill_html(text: str, tone: str) -> str:
    """A small rounded status label; ``tone`` is ``ok``, ``bad``, ``warn`` or ``todo``."""
    return f'<span class="ps-pill {tone}">{escape(text)}</span>'


def steps_html(steps: list[tuple[str, str]]) -> str:
    """Numbered step cards for the welcome page: ``(title, text)`` each."""
    cards = "".join(
        f'<div class="ps-step"><div class="ps-num">{number}</div>'
        f"<b>{escape(title)}</b><span>{escape(text)}</span></div>"
        for number, (title, text) in enumerate(steps, start=1)
    )
    return f'<div class="ps-steps">{cards}</div>'
