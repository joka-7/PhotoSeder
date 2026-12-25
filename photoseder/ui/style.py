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
/* the strip of steps: buttons that look like the status pills */
.st-key-ps_strip { background: var(--ps-brand-soft); border-radius: 14px; padding: 10px 14px;
  gap: 8px; }
.st-key-ps_strip .stButton > button { min-height: 0; padding: 3px 12px; border-radius: 999px;
  font-size: .8rem; font-weight: 700; background: transparent; color: var(--ps-muted);
  border: 1px solid #b9c2be; }
.st-key-ps_strip .stButton > button p { font-size: .8rem; font-weight: 700; }
.st-key-ps_strip [class*="st-key-ps_done_"] button { background: var(--ps-ok-bg);
  color: var(--ps-ok); border-color: transparent; }
.st-key-ps_strip [class*="st-key-ps_now_"] button { background: #fff; color: #8a4b00;
  border-color: #f0a020; box-shadow: 0 0 0 2px rgba(240, 160, 32, .25); }
.st-key-ps_strip .stButton > button:hover { border-color: var(--ps-brand); }
.st-key-ps_next { gap: 12px; margin-bottom: 6px; }
.st-key-ps_next .stButton > button { min-height: 0; padding: 3px 14px; }
.st-key-ps_next p { font-size: .98rem; }

/* the explanation on top of each tab */
.ps-help { display: flex; gap: 20px; align-items: center; border-radius: 18px;
  padding: 14px 20px; margin-bottom: 14px; border: 1px solid #d5e1ec;
  background: linear-gradient(135deg, #e6f0f8, #f8fbfe); }
.ps-help > img { height: 104px; flex: none; }
.ps-help > div { flex: 1; }
.ps-help h3 { padding: 0 0 2px; font-size: 1.2rem; color: #14213d; }
.ps-help h3 em { font-style: normal; font-size: .78rem; font-weight: 700; color: #14213d;
  background: #fbe3b8; border-radius: 999px; padding: 3px 11px; margin-inline-start: 8px;
  vertical-align: middle; white-space: nowrap; }
.ps-help p { margin: 0 0 8px; line-height: 1.55; color: #33415c; }
.ps-help ol { display: flex; flex-wrap: wrap; gap: 6px 26px; margin: 0; padding: 0;
  list-style: none; }
.ps-help li { display: flex; gap: 8px; align-items: center; margin: 0; flex: 1 1 230px;
  font-size: .92rem; color: #14213d; line-height: 1.4; }
@media (max-width: 900px) { .ps-help > img { display: none; } }

/* small photos in a row */
.ps-row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.ps-row img { height: 78px; max-width: 150px; object-fit: cover; border-radius: 7px; }
.ps-row span { font-weight: 700; color: var(--ps-muted); padding: 0 8px; }

.ps-page { display: grid; grid-template-columns: 1fr 1fr; gap: 5px; background: #fff;
  border: 1px solid var(--ps-line); border-radius: 4px; padding: 8px; height: 168px;
  overflow: hidden; margin-bottom: 10px; box-shadow: 0 3px 10px rgba(20, 33, 61, .1); }
.ps-page img { width: 100%; height: 100%; min-height: 0; object-fit: cover; }
.ps-page img:only-child, .ps-page img:first-child:nth-last-child(odd) { grid-column: 1 / -1; }

.st-key-ps_cut { background: #fff6e2; border: 2px solid #f0a020 !important; }
.st-key-ps_job { max-width: 720px; margin: 24px auto; padding: 26px; }

/* the guide: cards in the colours of the logo */
[class*="st-key-ps_card_"] { background: var(--ps-card); border-radius: 18px !important;
  border: 1px solid #d5e1ec !important; height: 100%; transition: transform .15s, box-shadow .15s; }
[class*="st-key-ps_card_"]:hover { transform: translateY(-3px);
  box-shadow: 0 10px 24px rgba(20, 33, 61, .12); }
[class*="st-key-ps_card_now_"] { border: 2px solid #f0a020 !important;
  box-shadow: 0 6px 18px rgba(240, 160, 32, .22); }
.ps-g-art { position: relative; border-radius: 12px; padding: 10px; text-align: center;
  background: linear-gradient(135deg, #e6f0f8, #f4f9fd); }
.ps-g-art img { height: 104px; max-width: 100%; }
[class*="st-key-ps_card_now_"] .ps-g-art { background: linear-gradient(135deg, #fdf0d8, #fffaf0); }
[class*="st-key-ps_card_done_"] .ps-g-art { background: linear-gradient(135deg, #e1f3ea, #f4fbf7); }
.ps-g-badge { position: absolute; top: 8px; inset-inline-start: 8px; border-radius: 999px;
  padding: 2px 10px; font-size: .74rem; font-weight: 700; background: var(--ps-ok); color: #fff; }
[class*="st-key-ps_card_now_"] .ps-g-badge { background: #f0a020; color: #14213d; }
.ps-g-title { display: flex; align-items: center; gap: 8px; margin: 12px 0 4px;
  font-weight: 800; font-size: 1.05rem; color: #14213d; }
.ps-g-num { display: inline-flex; flex: none; width: 26px; height: 26px; border-radius: 50%;
  align-items: center; justify-content: center; background: #1f6fb5; color: #fff;
  font-size: .85rem; }
.ps-g-text { color: var(--ps-muted); font-size: .9rem; line-height: 1.55; min-height: 4.7em; }
.ps-g-fact.none { visibility: hidden; }
.ps-g-fact { margin: 8px 0 12px; padding: 6px 10px; border-radius: 10px; background: #e6f0f8;
  color: #174a7a; font-size: .85rem; font-weight: 700; }
.ps-tour { text-align: center; }
.ps-tour img { height: 170px; max-width: 100%; }
.ps-tour h3 { text-align: center !important; color: #14213d; padding: 8px 0 4px; }
.ps-tour p { text-align: center !important; font-size: 1rem; line-height: 1.6; min-height: 5em; }
.ps-dots { display: flex; justify-content: center; gap: 7px; margin: 4px 0 14px; }
.ps-dots i { width: 9px; height: 9px; border-radius: 50%; background: #cbd8e4; }
.ps-dots i.on { width: 24px; border-radius: 6px; background: #1f6fb5; }
@media (prefers-reduced-motion: reduce) {
  [class*="st-key-ps_card_"] { transition: none; }
  [class*="st-key-ps_card_"]:hover { transform: none; } }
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
