"""PhotoSeder — Streamlit application.

Run with::

    streamlit run photoseder/ui/app.py

Architecture:
    The UI is a thin layer over :class:`photoseder.orchestrator.pipeline.Pipeline`.
    One pipeline per opened folder lives in ``st.session_state``; every widget
    mutates state through an ``on_click`` / ``on_change`` callback that calls a
    pipeline method, after which Streamlit reruns the script and redraws from
    the (already saved) project state. The UI holds no business logic and
    never touches image files except through the thumbnail cache.

    All texts come from :mod:`photoseder.ui.i18n`; the screen is either fully
    Hebrew (right to left) or fully English. Option lists hold language-neutral
    values and translate them with ``format_func``, so switching the language
    does not reset any widget.

    Everything runs on the local machine. The app makes no network requests;
    Streamlit's usage telemetry is disabled in ``.streamlit/config.toml``.
"""

from __future__ import annotations

import dataclasses
import html
import re
import sys
from datetime import date
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:  # Allows running without `pip install -e .`
    sys.path.insert(0, str(_REPO_ROOT))

from photoseder.domain.enums import (  # noqa: E402
    FileActionMode,
    LayoutTemplate,
    MetadataTarget,
    OrganizationStrategy,
    Orientation,
    PageSize,
    PrintLevel,
    RejectionCategory,
    SceneType,
)
from photoseder.domain.models import (  # noqa: E402
    PRINT_SIZES,
    OrganizeOptions,
    PhotoItem,
)
from photoseder.orchestrator.pipeline import (  # noqa: E402
    DEFAULT_ALBUM_FILENAME,
    GroupBy,
    Pipeline,
)
from photoseder.services.album_planner import (  # noqa: E402
    MAX_ALBUM_PAGES,
    AlbumFit,
    FitStatus,
)
from photoseder.services.folder_picker import pick_folder  # noqa: E402
from photoseder.services.folders import list_photo_folders  # noqa: E402
from photoseder.services.interfaces import ExportOptions  # noqa: E402
from photoseder.services.labels import album_file_name, day_label, event_label  # noqa: E402
from photoseder.services.layout_planner import (  # noqa: E402
    MAX_PHOTOS_PER_PAGE,
    compatible_templates,
)
from photoseder.services.organizer import COMPANION_STRATEGIES  # noqa: E402
from photoseder.services.problems import (  # noqa: E402
    Problem,
    detect_problems,
)
from photoseder.services.thumbnails import ThumbnailCache, jpeg_data_uri  # noqa: E402
from photoseder.ui.i18n import DEFAULT_LANGUAGE, EN, LANGUAGES, translate  # noqa: E402
from photoseder.ui.style import (  # noqa: E402
    BASE_CSS,
    hero_html,
    kpi_html,
    pill_html,
    steps_html,
)

GALLERY_COLUMNS = 4
DEFAULT_PER_PAGE = 24

STATUS_ALL = "all"
STATUS_KEEPERS = "keepers"
STATUS_HEROES = "heroes"
STATUS_QUALITY = "quality"
STATUS_DUPLICATES = "dups"
STATUS_MANUAL = "manual"
GALLERY_STATUSES = (
    STATUS_ALL,
    STATUS_KEEPERS,
    STATUS_HEROES,
    STATUS_QUALITY,
    STATUS_DUPLICATES,
    STATUS_MANUAL,
)

SORT_TIME = "time"
SORT_BEST = "best"
SORT_WORST = "worst"
SORT_SIZE = "size"
GALLERY_SORTS = (SORT_TIME, SORT_BEST, SORT_WORST, SORT_SIZE)

PRINT_SIZE_NAMES = [size.name for size in PRINT_SIZES]

STRATEGY_KEYS: dict[OrganizationStrategy, str] = {
    OrganizationStrategy.BY_DAY: "st_day",
    OrganizationStrategy.CULL_REJECTED: "st_cull",
    OrganizationStrategy.BY_EVENT: "st_event",
    OrganizationStrategy.BY_SCENE: "st_scene",
    OrganizationStrategy.BEST_OF_HEROES: "st_best",
    OrganizationStrategy.BY_PAGE: "st_page",
    OrganizationStrategy.RENAME_BY_DATE: "st_rename",
}

MODE_KEYS: dict[FileActionMode, str] = {
    FileActionMode.MOVE: "mode_move",
    FileActionMode.COPY: "mode_copy",
    FileActionMode.HARDLINK: "mode_link",
}

RTL_CSS = """
<style>
/* Only the page content flips. The pop-up layers (help bubbles, menus) stay
   left-to-right, otherwise Streamlit places them far from what was clicked. */
[data-testid="stMainBlockContainer"], [data-testid="stSidebarUserContent"],
[data-testid="stSidebarHeader"] { direction: rtl; text-align: right; }
[data-testid="stMainBlockContainer"] h1, [data-testid="stMainBlockContainer"] h2,
[data-testid="stMainBlockContainer"] h3, [data-testid="stMainBlockContainer"] h4,
[data-testid="stMainBlockContainer"] h5, [data-testid="stMainBlockContainer"] p,
[data-testid="stMainBlockContainer"] li, [data-testid="stSidebarUserContent"] p,
[data-testid="stSidebarUserContent"] label, [data-testid="stSidebarUserContent"] li,
[data-testid="stSidebarUserContent"] h1, [data-testid="stSidebarUserContent"] h3,
[data-testid="stCaptionContainer"], [data-testid="stAlert"],
[data-testid="stExpander"] summary { text-align: right; }
[data-testid="stTooltipContent"], [data-baseweb="popover"], [data-baseweb="tooltip"],
[data-baseweb="menu"] { direction: rtl; text-align: right; }
[data-baseweb="slider"], [data-testid="stDataFrame"], input[type="text"] { direction: ltr; }
code { direction: ltr; unicode-bidi: embed; }
/* our own HTML boxes: explicit, so no wrapped line can start on the left */
.ps-intro, .ps-step, .ps-kpi, .ps-sub, .ps-title, .ps-name, .ps-meta,
[data-testid="stMarkdownContainer"] { direction: rtl; text-align: right; }
.ps-chip { direction: ltr; }
/* windows opened with st.dialog (Google Photos steps, burst comparison) */
[data-testid="stDialog"] [role="dialog"] { direction: rtl; text-align: right; }
</style>
"""


# ------------------------------------------------------------------ language


def lang() -> str:
    """Return the active interface language (``"he"`` or ``"en"``)."""
    return st.session_state.get("lang", DEFAULT_LANGUAGE)


def lk(name: str) -> str:
    """Widget key that changes with the language.

    Streamlit keeps showing the old text of a select box whose option labels
    were translated but whose key did not change; a language-specific key makes
    the widget start fresh (with its default choice) after a language switch.
    """
    return f"{name}:{lang()}"


def t(key: str, **values: object) -> str:
    """Translate ``key`` into the active language."""
    return translate(lang(), key, **values)


def translate_error(error: Exception) -> str:
    """Show a pipeline error in the active language when it is a known one."""
    message = str(error)
    if message.startswith("Only keepers"):
        return t("err_only_keepers")
    if message.startswith("A page holds at most"):
        return t("err_page_full", n=MAX_PHOTOS_PER_PAGE)
    if "photo(s)" in message and "holds" in message:
        return t("err_template_small")
    if message.startswith("The album has no pages"):
        return t("err_no_pages")
    return message


def reason_text(photo: PhotoItem) -> str:
    """Explain a rejection in the active language."""
    reason = photo.rejection_reason or ""
    number = re.search(r"([0-9]+\.[0-9]+)", reason)
    value = number.group(1) if number else ""
    if reason.startswith("Burst duplicate"):
        return t("reason_dup_chosen") if photo.selection_locked else t("reason_dup")
    if reason.startswith("Rejected manually"):
        return t("reason_manual")
    for prefix, key in (
        ("Overexposed", "reason_expo_over"),
        ("Underexposed", "reason_expo_under"),
        ("Low contrast", "reason_expo_low"),
        ("Blurry", "reason_blur"),
        ("Low overall quality", "reason_low"),
    ):
        if reason.startswith(prefix):
            return t(key, v=value)
    return reason or t("rejected")


def scene_name(scene: SceneType) -> str:
    """Translated name of a scene type."""
    return t(f"scene_{scene.value}")


def shape_name(orientation: Orientation) -> str:
    """Translated name of a frame shape."""
    return t(f"shape_{orientation.value}")


def template_name(template: LayoutTemplate) -> str:
    """Translated name of an album page layout."""
    return t(f"tpl_{template.value}")


def inject_direction() -> None:
    """Switch the whole page to right-to-left for Hebrew."""
    if lang() == "he":
        st.markdown(RTL_CSS, unsafe_allow_html=True)


# --------------------------------------------------------------------- state


def pipeline() -> Pipeline | None:
    """Return the pipeline of the currently opened folder, if any."""
    return st.session_state.get("pipeline")


def thumbnails() -> ThumbnailCache:
    """Return the thumbnail cache of the currently opened folder."""
    return st.session_state["thumbnails"]


def flash(message: str, kind: str = "success") -> None:
    """Queue a message to show at the top of the next rerun (and as a toast)."""
    st.session_state.setdefault("flash", []).append((kind, message))


def show_flashes() -> None:
    """Display and clear queued messages.

    The messages are drawn inside a container that is created on every run,
    whether or not there is anything to show. That keeps the position of the
    elements below it (notably the tab bar) stable, so Streamlit does not
    reset the active tab when a message appears or disappears. Each message is
    also shown as a toast, which stays visible even when the page is scrolled.
    """
    area = st.container()
    for kind, message in st.session_state.pop("flash", []):
        getattr(area, kind)(message)
        st.toast(message)


def stars_text(count: int) -> str:
    """Render a star rating such as ``★★★★☆``."""
    return "★" * count + "☆" * (5 - count)


def relative(path: str, root: Path) -> str:
    """Show an absolute path relative to the project folder when possible."""
    try:
        return Path(path).relative_to(root).as_posix()
    except ValueError:
        return path


def intro(text: str) -> None:
    """Show an explanation in a soft green box (``**bold**`` is supported)."""
    safe = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(text)).replace("\n\n", "<br><br>")
    st.markdown(f'<div class="ps-intro">{safe}</div>', unsafe_allow_html=True)


def ltr(text: str) -> str:
    """Wrap a file name so it keeps its left-to-right order inside Hebrew text."""
    return f'<bdi dir="ltr">{text}</bdi>'


def print_size_text(photo: PhotoItem) -> str:
    """Short text such as ``A4`` for the largest sharp print size."""
    return photo.print_size.name if photo.print_size else "-"


# ------------------------------------------------------------------- sidebar


def same_folder(root: Path, text: str) -> bool:
    """``True`` when the typed path points at the opened folder."""
    try:
        return Path(text.strip().strip('"')).expanduser().resolve() == root
    except OSError:
        return False


def open_folder(folder_text: str, *, home: bool = True, from_scratch: bool = False) -> None:
    """Open a folder, load its cache and analyze new or changed photos.

    With ``from_scratch`` every image is read again instead of using the cache.
    """
    folder_text = folder_text.strip().strip('"')
    if not folder_text:
        st.sidebar.error(t("enter_folder"))
        return
    try:
        pipe = Pipeline(Path(folder_text))
    except (NotADirectoryError, OSError) as exc:
        st.sidebar.error(t("cannot_open", error=exc))
        return

    st.session_state["pipeline"] = pipe
    st.session_state["thumbnails"] = ThumbnailCache(pipe.root)
    if home or "home_root" not in st.session_state:
        st.session_state["home_root"] = str(pipe.root)
    for key in ("preview", "page_number", "gallery_page", "metadata_report"):
        st.session_state.pop(key, None)
    run_scan(pipe, from_scratch=from_scratch)


def run_scan(pipe: Pipeline, *, from_scratch: bool = False) -> None:
    """Scan the folder with a progress bar and report the outcome."""
    bar = st.sidebar.progress(0.0, text=t("looking"))

    def report(done: int, total: int, name: str) -> None:
        bar.progress(done / total, text=t("analyzing", done=done, total=total, name=name))

    result = pipe.scan_and_analyze(report, from_scratch=from_scratch)
    bar.empty()
    total = result.analyzed + result.cached
    if result.forced:
        flash(t("scan_scratch", n=total))
    elif result.reanalyzed_all:
        flash(t("scan_reread"))
    elif result.analyzed:
        flash(t("scan_changes", new=result.analyzed, same=result.cached))
    else:
        flash(t("scan_nochange", n=total))
    extras = []
    if result.moved:
        extras.append(t("scan_moved", n=result.moved))
    if result.removed:
        extras.append(t("scan_removed", n=result.removed))
    if extras:
        flash(t("scan_done", parts=", ".join(extras)))
    if result.errors:
        flash(t("unreadable_flash", n=len(result.errors)), "warning")


def go_to_folder(path: str) -> None:
    """Callback: open another folder on the next run."""
    st.session_state["pending_open"] = path


def render_folder_navigation(pipe: Pipeline) -> None:
    """Folder-by-folder work: jump between the day folders of the main folder."""
    home = Path(st.session_state.get("home_root", str(pipe.root)))
    folders = list_photo_folders(home)
    if not folders:
        return
    paths = [str(f.path) for f in folders]
    current = str(pipe.root)
    index = paths.index(current) if current in paths else None
    st.sidebar.subheader(t("nav_title"))
    st.sidebar.caption(t("nav_text"))
    if index is None:
        st.sidebar.caption(t("nav_at_home", n=len(folders)))
    else:
        st.sidebar.caption(
            t(
                "nav_at",
                i=index + 1,
                n=len(folders),
                name=folders[index].name,
                count=folders[index].photo_count,
            )
        )
    back, forward = st.sidebar.columns(2)
    back.button(
        t("nav_prev"),
        on_click=go_to_folder,
        args=(paths[index - 1] if index else paths[0],),
        disabled=index is None or index == 0,
        width="stretch",
        key="nav_prev",
    )
    forward.button(
        t("nav_next"),
        on_click=go_to_folder,
        args=(paths[0 if index is None else min(index + 1, len(paths) - 1)],),
        disabled=index is not None and index == len(paths) - 1,
        width="stretch",
        key="nav_next",
    )
    options = [str(home), *paths]
    st.sidebar.selectbox(
        t("nav_jump"),
        options,
        index=options.index(current) if current in options else 0,
        format_func=lambda value: (
            t("nav_main", name=home.name)
            if value == str(home)
            else next(f"{f.name} ({f.photo_count})" for f in folders if str(f.path) == value)
        ),
        key=lk("nav_jump"),
        on_change=lambda: go_to_folder(st.session_state[lk("nav_jump")]),
    )


def browse_for_folder() -> None:
    """Button callback: let the user pick the folder in the system's own dialog."""
    chosen = pick_folder(t("browse_title"))
    if chosen:
        st.session_state["pending_open"] = chosen
    else:
        st.session_state["browse_failed"] = True


def render_sidebar() -> None:
    """Language, folder selection and analysis settings."""
    st.sidebar.radio(
        t("language"),
        list(LANGUAGES),
        format_func=LANGUAGES.get,
        key="lang",
        horizontal=True,
    )
    st.sidebar.title("PhotoSeder")
    st.sidebar.caption(t("tagline"))

    pending = st.session_state.pop("pending_open", None)
    if pending:
        st.session_state["folder_text"] = pending
        open_folder(pending, home=False)

    pipe = pipeline()
    st.sidebar.button(
        t("browse"),
        key="browse_folder",
        icon=":material/folder_open:",
        type="primary",
        width="stretch",
        on_click=browse_for_folder,
    )
    if st.session_state.pop("browse_failed", False):
        st.sidebar.warning(t("browse_failed"))
    st.session_state.setdefault("folder_text", str(pipe.root) if pipe else "")
    folder_text = st.sidebar.text_input(
        t("photo_folder"),
        key="folder_text",
        placeholder=t("photo_folder_placeholder"),
        help=t("photo_folder_help"),
    )
    reopening = bool(pipe) and same_folder(pipe.root, folder_text)
    label = t("rescan") if reopening else t("open_scan")
    if st.sidebar.button(label, width="stretch", help=t("rescan_help") if reopening else None):
        open_folder(folder_text)
        st.rerun()
    if reopening and st.sidebar.button(
        t("rescan_scratch"), width="stretch", help=t("rescan_scratch_help")
    ):
        open_folder(folder_text, from_scratch=True)
        st.rerun()

    pipe = pipeline()
    if pipe is None:
        return

    render_folder_navigation(pipe)

    config = pipe.state.config
    st.sidebar.subheader(t("settings_title"))
    st.sidebar.caption(t("settings_intro"))
    key = f"{lk('cfg')}_{pipe.root}"  # each folder keeps its own sliders
    side = st.sidebar
    side.markdown(f"**{t('quality_section')}**")
    blur = side.slider(
        t("blur"),
        20,
        400,
        int(config.blur_threshold),
        step=10,
        help=t("blur_help"),
        key=f"{key}_blur",
    )
    reject = side.slider(
        t("reject_score"),
        0.20,
        0.70,
        float(config.reject_threshold),
        step=0.01,
        help=t("reject_score_help"),
        key=f"{key}_reject",
    )
    exposure_gate = side.slider(
        t("exposure_gate"),
        0.10,
        0.70,
        float(config.exposure_gate),
        step=0.01,
        help=t("exposure_gate_help"),
        key=f"{key}_exposure",
    )
    hero = side.slider(
        t("hero"),
        0.60,
        0.95,
        float(config.hero_threshold),
        step=0.01,
        help=t("hero_help"),
        key=f"{key}_hero",
    )
    hero_print = side.slider(
        t("hero_print"),
        0.0,
        0.9,
        float(config.hero_min_print_score),
        step=0.05,
        help=t("hero_print_help"),
        key=f"{key}_hero_print",
    )
    side.markdown(f"**{t('eyes_section')}**")
    eyes_min = side.slider(
        t("eyes_min"),
        0,
        30,
        round(config.eyes_check_min_face * 100),
        help=t("eyes_min_help"),
        key=f"{key}_eyes_min",
    )
    detector_key = f"detector_{pipe.face_detector_name}"
    if detector_key in EN:
        side.caption(t(detector_key))
    eyes_strict = side.checkbox(
        t("eyes_strict"),
        value=config.eyes_check_strict,
        help=t("eyes_strict_help"),
        key=f"{key}_eyes_strict",
    )
    side.markdown(f"**{t('similar_section')}**")
    window = side.slider(
        t("window"),
        1,
        60,
        int(config.burst_window_seconds),
        help=t("window_help"),
        key=f"{key}_window",
    )
    hamming = side.slider(
        t("hamming"),
        0,
        16,
        int(config.burst_hamming_distance),
        help=t("hamming_help"),
        key=f"{key}_hamming",
    )
    similar_anywhere = side.checkbox(
        t("similar_anywhere"),
        value=config.similar_anywhere,
        help=t("similar_anywhere_help"),
        key=f"{key}_similar",
    )
    gap = side.slider(
        t("gap"),
        0.5,
        12.0,
        float(config.event_gap_hours),
        step=0.5,
        help=t("gap_help"),
        key=f"{key}_gap",
    )
    # The sliders are live: whenever they differ from the thresholds the saved
    # decisions were computed with, re-score from the cached measurements.
    report = pipe.update_config(
        dataclasses.replace(
            config,
            blur_threshold=float(blur),
            reject_threshold=reject,
            exposure_gate=exposure_gate,
            hero_threshold=hero,
            hero_min_print_score=hero_print,
            burst_window_seconds=float(window),
            burst_hamming_distance=hamming,
            similar_anywhere=similar_anywhere,
            eyes_check_min_face=eyes_min / 100,
            eyes_check_strict=eyes_strict,
            event_gap_hours=gap,
        )
    )
    if report.changed:
        for stale in ("preview", "gallery_page"):
            st.session_state.pop(stale, None)
        st.session_state["last_rescore"] = t(
            "settings_last", out=report.newly_rejected, back=report.newly_kept
        )
        flash(
            t(
                "rescored",
                n=report.rescored,
                out=report.newly_rejected,
                back=report.newly_kept,
            )
        )
    stats = pipe.stats()
    st.sidebar.success(
        t("settings_now", kept=stats.keepers, total=stats.total)
        + " "
        + st.session_state.get("last_rescore", "")
    )
    st.sidebar.caption(t("settings_foot"))


# --------------------------------------------------------------- tab 1: cull


def on_toggle_selected(photo_id: str, selected: bool) -> None:
    """Callback: restore or reject a photo."""
    pipeline().set_selected(photo_id, selected)


def on_scene_change(photo_id: str, key: str) -> None:
    """Callback: override the scene type."""
    pipeline().set_scene(photo_id, SceneType(st.session_state[key]))


def on_rating_change(photo_id: str, key: str) -> None:
    """Callback: override the star rating."""
    pipeline().set_rating(photo_id, int(st.session_state[key]))


def on_reset_overrides(photo_id: str) -> None:
    """Callback: drop manual decisions for a photo."""
    pipeline().reset_overrides(photo_id)


def filter_photos(
    photos: list[PhotoItem],
    status: str,
    scenes: list[str],
    shapes: list[str] | None = None,
    min_stars: int = 1,
    events: list[str] | None = None,
    min_print: str | None = None,
) -> list[PhotoItem]:
    """Apply the gallery's filters (status, type, shape, stars, event, print size)."""
    predicates = {
        STATUS_ALL: lambda p: True,
        STATUS_KEEPERS: lambda p: p.is_selected,
        STATUS_HEROES: lambda p: p.is_selected and p.star_rating == 5,
        STATUS_QUALITY: lambda p: p.rejection_category is RejectionCategory.QUALITY,
        STATUS_DUPLICATES: lambda p: p.rejection_category is RejectionCategory.DUPLICATE,
        STATUS_MANUAL: lambda p: p.rejection_category is RejectionCategory.MANUAL,
    }
    matches = predicates[status]
    needed = PRINT_SIZE_NAMES.index(min_print) if min_print in PRINT_SIZE_NAMES else None

    def print_ok(photo: PhotoItem) -> bool:
        if needed is None:
            return True
        size = photo.print_size
        return size is not None and PRINT_SIZE_NAMES.index(size.name) >= needed

    return [
        photo
        for photo in photos
        if matches(photo)
        and (not scenes or photo.scene.value in scenes)
        and (not shapes or photo.orientation.value in shapes)
        and photo.star_rating >= min_stars
        and (not events or photo.cluster_id in events)
        and print_ok(photo)
    ]


def card_image_html(photo: PhotoItem, problems: list[Problem]) -> str | None:
    """The thumbnail with its problems written on it, as HTML.

    Red labels are defects that lead to rejection, orange ones are warnings.
    """
    thumb = thumbnails().path_for(photo)
    if thumb is None:
        return None
    try:
        data = thumb.read_bytes()
    except OSError:
        return None
    labels = "".join(
        f'<span style="background:{"#c0392b" if p.is_serious else "#d97706"};color:#fff;'
        "padding:2px 9px;border-radius:12px;font-size:12px;font-weight:600;"
        f'box-shadow:0 1px 3px rgba(0,0,0,.4)">{"⛔" if p.is_serious else "⚠"} '
        f"{t(f'prob_{p.value}')}</span>"
        for p in problems
    )
    border = "3px solid #c0392b" if not photo.is_selected else "3px solid transparent"
    return (
        '<div style="position:relative;line-height:0">'
        f'<img src="{jpeg_data_uri(data)}" alt="{html.escape(photo.name)}" '
        f'style="width:100%;border-radius:8px;border:{border};box-sizing:border-box">'
        '<div style="position:absolute;top:8px;left:8px;right:8px;display:flex;'
        f'flex-wrap:wrap;gap:4px;line-height:1.2;direction:{"rtl" if lang() == "he" else "ltr"}">'
        f"{labels}</div></div>"
    )


def open_comparison(photo_id: str) -> None:
    """Open the side-by-side window for a rejected burst photo."""
    st.dialog(t("compare_title"), width="large")(render_comparison)(photo_id)


def render_comparison(photo_id: str) -> None:
    """Show the kept photo of a burst next to a rejected one, with a one-click swap."""
    pipe = pipeline()
    photo = pipe.state.photos.get(photo_id)
    winner = pipe.burst_winner(photo_id) if photo is not None else None
    if photo is None or winner is None or photo.is_selected:
        st.info(t("compare_gone"))
        return
    st.caption(t("compare_help"))
    left, right = st.columns(2)
    config = pipe.state.config
    sides = ((left, winner, t("compare_kept")), (right, photo, t("compare_other")))
    for column, shown, title in sides:
        with column:
            st.markdown(f"**{title}**")
            image = card_image_html(shown, detect_problems(shown, config))
            if image is not None:
                st.markdown(image, unsafe_allow_html=True)
            metrics = shown.metrics
            st.markdown(
                f'<div class="ps-name">{ltr(html.escape(shown.name))}</div>'
                f'<div class="ps-meta">{t("score", value=f"{metrics.overall_score:.2f}")}<br>'
                f"{t('compare_sharp', value=f'{metrics.sharpness:.2f}')}<br>"
                f"{t('compare_eyes', value=f'{metrics.eyes_open:.2f}')}<br>"
                f"{ltr(f'{shown.width}x{shown.height}')}</div>",
                unsafe_allow_html=True,
            )
    swap, close = st.columns(2)
    if swap.button(t("compare_swap"), type="primary", width="stretch"):
        pipe.swap_burst_winner(photo_id)
        flash(t("compare_swapped"))
        st.rerun()
    if close.button(t("compare_close"), width="stretch"):
        st.rerun()


def render_photo_card(photo: PhotoItem) -> None:
    """One gallery card: thumbnail, facts and the curation controls."""
    with st.container(border=True):
        image_html = card_image_html(photo, detect_problems(photo, pipeline().state.config))
        if image_html is not None:
            st.markdown(image_html, unsafe_allow_html=True)
        else:
            st.warning(t("preview_missing"))

        metrics = photo.metrics
        if photo.is_selected:
            status = pill_html(t("kept_restored") if photo.selection_locked else t("kept"), "ok")
        else:
            status = pill_html(reason_text(photo), "bad")
        st.markdown(
            f'<div class="ps-name">{ltr(html.escape(photo.name))}</div>'
            f"{status}"
            f'<div class="ps-meta">{stars_text(photo.star_rating)} · '
            f"{t('score', value=f'{metrics.overall_score:.2f}')}<br>"
            f"{ltr(f'{photo.captured_at:%Y-%m-%d %H:%M}')}<br>"
            f"{shape_name(photo.orientation)} · {scene_name(photo.scene)} · "
            f"{ltr(f'{photo.width}x{photo.height}')} · {print_size_text(photo)}</div>",
            unsafe_allow_html=True,
        )

        st.button(
            t("reject_btn") if photo.is_selected else t("restore_btn"),
            key=f"toggle_{photo.photo_id}",
            on_click=on_toggle_selected,
            args=(photo.photo_id, not photo.is_selected),
            type="secondary" if photo.is_selected else "primary",
            width="stretch",
        )

        if photo.is_selected and not photo.selection_locked:
            st.button(
                t("pin_btn"),
                key=f"pin_{photo.photo_id}",
                on_click=on_toggle_selected,
                args=(photo.photo_id, True),
                help=t("pin_help"),
                width="stretch",
            )

        if (
            not photo.is_selected
            and photo.burst_id is not None
            and pipeline().burst_winner(photo.photo_id) is not None
            and st.button(t("compare_btn"), key=f"compare_{photo.photo_id}", width="stretch")
        ):
            open_comparison(photo.photo_id)

        scene_key, rating_key = lk(f"scene_{photo.photo_id}"), f"rating_{photo.photo_id}"
        st.session_state[scene_key] = photo.scene.value
        st.session_state[rating_key] = photo.star_rating
        left, right = st.columns(2)
        left.selectbox(
            t("scene_field"),
            [scene.value for scene in SceneType],
            key=scene_key,
            format_func=lambda value: scene_name(SceneType(value)),
            on_change=on_scene_change,
            args=(photo.photo_id, scene_key),
            help=t("scene_help"),
        )
        right.selectbox(
            t("stars_field"),
            [5, 4, 3, 2, 1],
            key=rating_key,
            on_change=on_rating_change,
            args=(photo.photo_id, rating_key),
        )

        with st.popover(t("details"), width="stretch"):
            st.markdown(
                f"`{photo.rel_path}`  \n"
                + t(
                    "detail_size",
                    w=photo.width,
                    h=photo.height,
                    mp=f"{photo.megapixels:.1f}",
                    shape=shape_name(photo.orientation),
                )
            )
            print_line = (
                t("detail_print", size=photo.print_size.name, score=f"{photo.print_score:.2f}")
                if photo.print_size
                else t("detail_print_none", score=f"{photo.print_score:.2f}")
            )
            lines = [
                t(
                    "detail_sharp",
                    v=f"{metrics.sharpness:.2f}",
                    raw=f"{metrics.laplacian_variance:.0f}",
                ),
                t(
                    "detail_expo",
                    v=f"{metrics.exposure:.2f}",
                    low=f"{metrics.clipped_low:.1%}",
                    high=f"{metrics.clipped_high:.1%}",
                ),
                t("detail_res", v=f"{metrics.resolution:.2f}"),
                print_line,
                t(
                    "detail_faces",
                    n=metrics.face_count,
                    area=f"{metrics.face_area_ratio:.1%}",
                    eyes=f"{metrics.eyes_open:.2f}",
                ),
                t("detail_event", event=event_label(photo.cluster_id or "-", lang())),
            ]
            if photo.burst_id:
                lines.append(t("detail_burst"))
            st.markdown("\n".join(f"- {line}" for line in lines))
            locked = photo.scene_locked or photo.rating_locked or photo.selection_locked
            st.button(
                t("reset_auto"),
                key=f"reset_{photo.photo_id}",
                on_click=on_reset_overrides,
                args=(photo.photo_id,),
                disabled=not locked,
            )


def render_statistics(pipe: Pipeline) -> None:
    """Dashboard: summary tiles, then shape / type and stars / print size."""
    stats = pipe.stats()
    st.markdown(
        kpi_html(
            [
                (t("total"), stats.total, "", t("total_help")),
                (t("keepers"), stats.keepers, "ok", t("keepers_help")),
                (t("stars5"), stats.heroes, "gold", t("stars5_help")),
                (t("avg_score"), f"{stats.average_score:.2f}", "blue", t("avg_score_help")),
            ]
        )
        + kpi_html(
            [
                (t("rej_quality"), stats.rejected_quality, "bad", t("rej_quality_help")),
                (t("rej_dups"), stats.rejected_duplicates, "warn", t("rej_dups_help")),
                (t("rej_manual"), stats.rejected_manual, "bad", t("rej_manual_help")),
            ],
            columns=3,
        ),
        unsafe_allow_html=True,
    )

    with st.container(border=True):
        shape_col, scene_col = st.columns([4, 5])
        with shape_col:
            st.markdown(f"##### {t('stats_shape')}", help=t("shape_help"))
            cols = st.columns(3)
            for column, orientation in zip(cols, Orientation, strict=True):
                column.metric(shape_name(orientation), stats.orientations.get(orientation, 0))
        with scene_col:
            st.markdown(f"##### {t('stats_scene')}", help=t("scene_help"))
            cols = st.columns(4)
            for column, scene in zip(cols, SceneType, strict=True):
                column.metric(scene_name(scene), stats.scenes.get(scene, 0))

    with st.container(border=True):
        stars_col, print_col = st.columns([3, 4])
        with stars_col:
            st.markdown(f"##### {t('stats_stars')}")
            cols = st.columns(5)
            for column, stars in zip(cols, range(5, 0, -1), strict=True):
                column.metric(f"{stars} \u2605", stats.stars.get(stars, 0))
        with print_col:
            st.markdown(f"##### {t('stats_print')}", help=t("stats_print_help"))
            names = [*PRINT_SIZE_NAMES, "-"]
            cols = st.columns(len(names))
            for column, name in zip(cols, names, strict=True):
                column.metric(name, stats.print_sizes.get(name, 0))


def on_gallery_page(target: int) -> None:
    """Callback: show another gallery page."""
    st.session_state["gallery_page"] = target


def render_gallery_nav(current: int, page_count: int, where: str) -> None:
    """First / previous / next / last buttons with the page position."""
    if page_count <= 1:
        return
    cols = st.columns([1, 1, 2, 1, 1])
    jumps = (
        (cols[0], "first", 1, current > 1),
        (cols[1], "prev", current - 1, current > 1),
        (cols[3], "next", current + 1, current < page_count),
        (cols[4], "last", page_count, current < page_count),
    )
    for column, name, target, enabled in jumps:
        column.button(
            t(f"gal_{name}"),
            key=f"gal_{name}_{where}",
            on_click=on_gallery_page,
            args=(target,),
            disabled=not enabled,
            width="stretch",
        )
    label = t("page_of", cur=current, n=page_count)
    cols[2].markdown(
        f"<div style='text-align:center;padding-top:6px'>{label}</div>", unsafe_allow_html=True
    )


def render_cull_tab(pipe: Pipeline) -> None:
    """Tab 1: dashboard metrics and the interactive curation gallery."""
    intro(t("cull_intro"))
    render_statistics(pipe)

    if pipe.state.unreadable:
        with st.expander(t("unreadable_title", n=len(pipe.state.unreadable))):
            for rel_path, reason in sorted(pipe.state.unreadable.items()):
                st.markdown(f"- `{rel_path}` — {reason}")

    st.divider()
    st.markdown(f"**{t('filters')}**")
    row1 = st.columns(4)
    status = row1[0].selectbox(
        t("f_show"), GALLERY_STATUSES, format_func=lambda s: t(f"f_{s}"), key=lk("gallery_status")
    )
    scenes = row1[1].multiselect(
        t("f_scene"),
        [scene.value for scene in SceneType],
        format_func=lambda value: scene_name(SceneType(value)),
        key=lk("gallery_scenes"),
        placeholder=t("f_all_scenes"),
        help=t("scene_help"),
    )
    shapes = row1[2].multiselect(
        t("f_shape"),
        [o.value for o in Orientation],
        format_func=lambda value: shape_name(Orientation(value)),
        key=lk("gallery_shapes"),
        placeholder=t("f_all_shapes"),
        help=t("shape_help"),
    )
    min_stars = row1[3].selectbox(
        t("f_stars"), [1, 2, 3, 4, 5], key="gallery_min_stars", format_func=stars_text
    )
    row2 = st.columns([3, 2, 2, 1])
    event_ids = [c.cluster_id for c in pipe.state.clusters]
    events = row2[0].multiselect(
        t("f_event"),
        event_ids,
        format_func=lambda cid: event_label(cid, lang()),
        key=lk("gallery_events"),
        placeholder=t("f_all_events"),
    )
    min_print = row2[1].selectbox(
        t("f_print"),
        [None, *PRINT_SIZE_NAMES],
        format_func=lambda name: t("f_print_any") if name is None else name,
        key=lk("gallery_min_print"),
        help=t("stats_print_help"),
    )
    order = row2[2].selectbox(
        t("f_sort"), GALLERY_SORTS, format_func=lambda s: t(f"sort_{s}"), key=lk("gallery_sort")
    )

    photos = filter_photos(
        pipe.state.chronological(), status, scenes, shapes, min_stars, events, min_print
    )
    if order in (SORT_BEST, SORT_WORST):
        photos.sort(key=lambda p: p.metrics.overall_score, reverse=(order == SORT_BEST))
    elif order == SORT_SIZE:
        photos.sort(key=lambda p: p.width * p.height, reverse=True)
    if not photos:
        st.info(t("no_match"))
        return

    per_page = int(
        row2[3].number_input(
            t("per_page"),
            4,
            500,
            DEFAULT_PER_PAGE,
            step=4,
            key="gallery_per_page",
            help=t("per_page_help"),
        )
    )
    page_count = (len(photos) - 1) // per_page + 1
    current = min(max(st.session_state.get("gallery_page", 1), 1), page_count)
    st.session_state["gallery_page"] = current
    start = (current - 1) * per_page
    visible = photos[start : start + per_page]
    render_gallery_nav(current, page_count, "top")
    st.caption(t("showing", a=start + 1, b=start + len(visible), c=len(photos)))

    for row_start in range(0, len(visible), GALLERY_COLUMNS):
        columns = st.columns(GALLERY_COLUMNS)
        for column, photo in zip(
            columns, visible[row_start : row_start + GALLERY_COLUMNS], strict=False
        ):
            with column:
                render_photo_card(photo)
    render_gallery_nav(current, page_count, "bottom")


# ----------------------------------------------------------- tab 2: organize


def organize_options(strategy: OrganizationStrategy) -> OrganizeOptions:
    """Draw the folder options and return what the user chose."""
    cull = strategy is OrganizationStrategy.CULL_REJECTED
    renaming = strategy is OrganizationStrategy.RENAME_BY_DATE
    if strategy not in COMPANION_STRATEGIES and not cull:
        return OrganizeOptions()

    st.markdown(f"**{t('options')}**")
    companions = st.checkbox(
        t("companions_on"),
        key=f"organize_companions_{strategy.value}",
        help=t("companions_help"),
    )
    if cull:
        return OrganizeOptions(include_companions=companions)
    if strategy is OrganizationStrategy.BY_PAGE:
        numbered = st.checkbox(
            t("page_numbering"),
            value=True,
            key="organize_page_numbering",
            help=t("page_numbering_help"),
        )
        return OrganizeOptions(include_companions=companions, number_in_page=numbered)
    max_per_folder: int | None = None
    if not renaming and strategy is not OrganizationStrategy.BY_DAY:
        limit_cols = st.columns([3, 2])
        if limit_cols[0].checkbox(t("limit_on"), key="organize_limit_on", help=t("limit_on_help")):
            max_per_folder = int(
                limit_cols[1].number_input(
                    t("limit_n"), 1, 100_000, 30, key="organize_limit_n", help=t("limit_n_help")
                )
            )
    rename = renaming or st.checkbox(
        t("rename_on"),
        value=strategy is OrganizationStrategy.BY_DAY,
        key=f"organize_rename_{strategy.value}",
        help=t("rename_on_help"),
    )
    keep_old = bool(rename) and st.checkbox(
        t("rename_keep"), key="organize_keep", help=t("rename_keep_help")
    )
    return OrganizeOptions(
        max_per_folder=max_per_folder,
        rename_by_date=bool(rename),
        keep_original_name=keep_old,
        include_companions=companions,
    )


def render_rename_section(pipe: Pipeline) -> None:
    """Rename photos: one by one, or a whole group with a name and a running number."""
    st.subheader(t("rename_header"))
    st.caption(t("rename_text"))
    mode = st.radio(
        t("rename_mode"),
        ["one", "many"],
        format_func=lambda value: t(f"rename_mode_{value}"),
        horizontal=True,
        key=lk("rename_mode"),
    )
    if mode == "one":
        photos = sorted(pipe.state.photos.values(), key=lambda p: (p.captured_at, p.rel_path))
        if not photos:
            return
        chosen = st.selectbox(
            t("rename_pick"),
            photos,
            format_func=lambda p: p.rel_path,
            key=lk("rename_pick"),
        )
        new_stem = st.text_input(
            t("rename_new"), value=Path(chosen.name).stem, key=f"rename_one_{chosen.photo_id}"
        )
        names = {chosen.photo_id: new_stem.strip()} if new_stem.strip() else {}
    else:
        cols = st.columns([3, 2, 2])
        prefix = cols[0].text_input(t("rename_prefix"), value="", key="rename_prefix")
        start = int(cols[1].number_input(t("rename_start"), 1, 100_000, 1, key="rename_start"))
        only_kept = cols[2].checkbox(t("rename_only_kept"), value=True, key="rename_only_kept")
        if not prefix.strip():
            st.info(t("rename_need_prefix"))
            return
        names = pipe.numbered_names(prefix, only_kept=only_kept, start=start)
    if not names:
        return
    plan = pipe.preview_rename(names)
    if not plan:
        st.info(t("rename_same"))
        return
    st.markdown(t("rename_will", n=len(plan)))
    st.dataframe(
        [
            {
                t("rename_col_old"): Path(tx.source).name,
                t("rename_col_new"): Path(tx.destination).name,
            }
            for tx in plan[:200]
        ],
        width="stretch",
        hide_index=True,
    )
    if len(plan) > 200:
        st.caption(t("rename_more", n=len(plan) - 200))
    buttons = st.columns(2)
    if buttons[0].button(t("rename_btn"), type="primary", key="rename_go"):
        batch = pipe.rename_photos(names)
        flash(t("rename_done", n=batch.executed_count))
        st.rerun()
    if buttons[1].button(
        t("undo_btn"), disabled=not pipe.can_undo_organization(), key="rename_undo"
    ):
        pipe.undo_last_organization()
        flash(t("rename_undone"))
        st.rerun()


def render_organize_tab(pipe: Pipeline) -> None:
    """Tab 2: folder organization with dry run, undo and EXIF tagging."""
    intro(t("org_intro"))
    st.subheader(t("org_header"))
    left, right = st.columns(2)
    strategy = left.selectbox(
        t("strategy"),
        list(OrganizationStrategy),
        format_func=lambda s: t(STRATEGY_KEYS[s]),
        key=lk("organize_strategy"),
    )
    left.caption(t(f"{STRATEGY_KEYS[strategy]}_help"))
    renaming = strategy is OrganizationStrategy.RENAME_BY_DATE
    mode = right.selectbox(
        t("mode"),
        list(FileActionMode),
        format_func=lambda m: t(MODE_KEYS[m]),
        key=lk("organize_mode"),
        help=t("mode_help"),
        disabled=renaming,
    )
    if renaming:
        right.caption(t("mode_fixed_rename"))
    elif strategy is OrganizationStrategy.CULL_REJECTED and mode is not FileActionMode.MOVE:
        right.caption(t("mode_cull_note"))
    else:
        right.caption(t("mode_safe"))

    options = organize_options(strategy)
    if strategy is OrganizationStrategy.BY_PAGE and not pipe.state.pages:
        st.warning(t("no_album_pages"))
    if options.max_per_folder is not None:
        skipped = pipe.skipped_by_limit(strategy, options)
        if skipped:
            st.caption(t("limit_note", n=skipped))

    signature = (strategy, mode, options)
    buttons = st.columns(3)
    if buttons[0].button(t("preview_btn"), width="stretch"):
        st.session_state["preview"] = (
            signature,
            pipe.preview_organization(strategy, mode, options),
        )
    if buttons[1].button(t("run_btn"), type="primary", width="stretch"):
        batch = pipe.execute_organization(strategy, mode, options)
        st.session_state.pop("preview", None)
        failed = len(batch.transactions) - batch.executed_count
        if not batch.transactions:
            flash(t("nothing_to_do"), "info")
        else:
            extra = t("done_skipped", n=failed) if failed else ""
            flash(
                t(
                    "done_flash",
                    name=t(STRATEGY_KEYS[strategy]),
                    n=batch.executed_count,
                    extra=extra,
                )
            )
        st.rerun()
    if buttons[2].button(
        t("undo_btn"),
        width="stretch",
        disabled=not pipe.can_undo_organization(),
        help=t("undo_help"),
    ):
        batch = pipe.undo_last_organization()
        st.session_state.pop("preview", None)
        if batch is not None:
            stuck = batch.executed_count
            flash(
                t(
                    "undone_flash",
                    name=t(STRATEGY_KEYS[batch.strategy]),
                    n=len(batch.transactions) - stuck,
                    extra=t("undone_stuck", n=stuck) if stuck else "",
                )
            )
        st.rerun()

    stored = st.session_state.get("preview")
    if stored and stored[0] == signature:
        transactions = stored[1]
        if not transactions:
            st.info(t("dry_nothing"))
        else:
            st.markdown(t("dry_title", n=len(transactions)))
            st.dataframe(
                [
                    {
                        t("col_action"): t(f"action_{tx.mode.value}"),
                        t("col_source"): relative(tx.source, pipe.root),
                        t("col_dest"): relative(tx.destination, pipe.root),
                        t("col_note"): tx.note,
                    }
                    for tx in transactions
                ],
                width="stretch",
                hide_index=True,
            )

    st.divider()
    render_rename_section(pipe)

    st.divider()
    st.subheader(t("exif_header"))
    st.caption(t("exif_text"))
    targets = {
        MetadataTarget.EXIF: t("target_exif"),
        MetadataTarget.XMP: t("target_xmp"),
        MetadataTarget.BOTH: t("target_both"),
    }
    target = st.radio(
        t("target_label"),
        list(targets),
        format_func=targets.get,
        key=lk("metadata_target"),
        horizontal=True,
        help=t("target_help"),
    )
    if st.button(t("exif_btn"), type="primary"):
        bar = st.progress(0.0, text=t("exif_progress"))
        report = pipe.write_metadata(
            lambda done, total, name: bar.progress(
                done / total, text=t("exif_item", done=done, total=total, name=name)
            ),
            target,
        )
        bar.empty()
        st.session_state["metadata_report"] = report
    report = st.session_state.get("metadata_report")
    if report is not None:
        cols = st.columns(4)
        cols[0].metric(t("exif_written"), report.written)
        cols[1].metric(t("exif_skipped"), report.skipped)
        cols[2].metric(t("exif_sidecars"), report.sidecars)
        cols[3].metric(t("exif_failed"), report.failed)
        if report.failures:
            with st.expander(t("failures")):
                for rel_path, reason in report.failures.items():
                    st.markdown(f"- `{rel_path}` — {reason}")


# -------------------------------------------------------------- tab 3: album


def progress_steps(pipe: Pipeline) -> list[tuple[str, bool]]:
    """The guided steps with their done state, in the order a user takes them."""
    fit = pipe.album_fit()
    return [
        ("prog_scan", bool(pipe.state.photos)),
        ("prog_name", bool(pipe.album_title)),
        ("prog_plan", pipe.album_goal is not None),
        ("prog_fit", fit is not None and fit.status is FitStatus.FIT),
        ("prog_album", bool(pipe.state.pages)),
        ("prog_export", bool(st.session_state.get("export_path"))),
    ]


NEXT_STEP_KEYS = ("", "next_name", "next_plan", "next_fit", "next_album", "next_export")


def render_progress(pipe: Pipeline) -> None:
    """A strip of status pills and a hint for the next step."""
    steps = progress_steps(pipe)
    pills = " ".join(pill_html(t(key), "ok" if done else "warn") for key, done in steps)
    st.markdown(f'<div class="ps-intro">{pills}</div>', unsafe_allow_html=True)
    pending = next((index for index, (_, done) in enumerate(steps) if not done), None)
    st.caption(t("next_done") if pending is None else t(NEXT_STEP_KEYS[pending]))


def render_goal_banner(pipe: Pipeline) -> None:
    """One line with the plan and how many photos are kept (shown in the cull tab)."""
    goal = pipe.album_goal
    if goal is None:
        return
    st.caption(
        t(
            "goal_banner",
            kept=len(pipe.keepers()),
            target=goal.target_photos,
            pages=goal.pages,
            per=goal.photos_per_page,
        )
    )


COMMON_PAGE_COUNTS = (8, 10, 12, 16, 20, 24, 30, 32, 40, 48, 60, 80, 100)
OTHER_PAGE_COUNT = 0  # selectbox value that means "type a number"
SUGGESTIONS_PER_ROW = 4
SUGGESTIONS_STEP = 8


def render_suggestions(chosen: list[PhotoItem], *, adding: bool, key: str) -> None:
    """Show the suggested photos themselves, each with its own add / remove button."""
    st.markdown(f"**{t('fit_suggest_add' if adding else 'fit_suggest_remove')}**")
    limit_key = f"{key}_shown"
    shown = st.session_state.get(limit_key, SUGGESTIONS_STEP)
    visible = chosen[:shown]
    for start in range(0, len(visible), SUGGESTIONS_PER_ROW):
        row = visible[start : start + SUGGESTIONS_PER_ROW]
        for column, photo in zip(st.columns(SUGGESTIONS_PER_ROW), row, strict=False):
            with column, st.container(border=True):
                image_html = card_image_html(photo, [])
                if image_html is not None:
                    st.markdown(image_html, unsafe_allow_html=True)
                st.markdown(
                    f'<div class="ps-meta">{stars_text(photo.star_rating)} · '
                    f"{t('score', value=f'{photo.metrics.overall_score:.2f}')}<br>"
                    f"{ltr(f'{photo.captured_at:%Y-%m-%d %H:%M}')}</div>",
                    unsafe_allow_html=True,
                )
                st.button(
                    t("fit_add_one" if adding else "fit_remove_one"),
                    key=f"{key}_sug_{photo.photo_id}",
                    on_click=on_toggle_selected,
                    args=(photo.photo_id, adding),
                    type="primary" if adding else "secondary",
                    width="stretch",
                )
    if len(chosen) > shown and st.button(t("fit_more", n=len(chosen) - shown), key=f"{key}_more"):
        st.session_state[limit_key] = shown + SUGGESTIONS_STEP
        st.rerun()


def render_plan_tab(pipe: Pipeline) -> None:
    """Tab 0: album name, size goal and help to reach it."""
    intro(t("plan_intro"))
    render_gphotos_button("plan")
    key = f"plan_{pipe.root}"
    goal = pipe.album_goal
    name = st.text_input(
        t("plan_name"), value=pipe.album_title, key=f"{key}_name", help=t("plan_name_help")
    )
    if name.strip() != pipe.album_title:
        pipe.set_album_title(name)
        st.session_state["export_title"] = pipe.album_title or t("default_title")
        st.session_state["export_filename"] = album_file_name(pipe.album_title)
    left, right = st.columns(2)
    current_pages = goal.pages if goal else 20
    choices = sorted({*COMMON_PAGE_COUNTS, current_pages})
    picked = left.selectbox(
        t("plan_pages"),
        [*choices, OTHER_PAGE_COUNT],
        index=choices.index(current_pages),
        format_func=lambda n: t("plan_pages_other") if n == OTHER_PAGE_COUNT else str(n),
        key=f"{key}_pages",
    )
    pages = (
        left.number_input(t("plan_pages_custom"), 1, MAX_ALBUM_PAGES, current_pages, key=f"{key}_n")
        if picked == OTHER_PAGE_COUNT
        else picked
    )
    per_page = right.slider(
        t("plan_per_page"),
        1,
        MAX_PHOTOS_PER_PAGE,
        goal.photos_per_page if goal else 2,
        key=f"{key}_per",
    )
    if st.button(t("plan_save"), type="primary"):
        saved = pipe.set_album_goal(int(pages), int(per_page))
        flash(t("plan_saved", pages=saved.pages, per=saved.photos_per_page))
        st.rerun()

    fit = pipe.album_fit()
    if fit is None:
        st.info(t("plan_none"))
        return
    goal = pipe.album_goal
    assert goal is not None  # a fit exists only with a goal
    st.success(
        t(
            "plan_summary",
            pages=goal.pages,
            per=goal.photos_per_page,
            needed=fit.target,
            kept=fit.selected,
        )
    )
    st.caption(t("plan_next_fit") if fit.status is not FitStatus.FIT else t("fit_fit"))


def render_fit_tab(pipe: Pipeline) -> None:
    """Tab: bring the number of kept photos to the plan, by days or by quality."""
    fit = pipe.album_fit()
    if fit is None:
        st.info(t("fit_needs_plan"))
        return
    key = f"fit_{pipe.root}"
    match fit.status:
        case FitStatus.FIT:
            st.success(t("fit_fit"))
        case FitStatus.SHORT:
            st.warning(t("fit_short", n=-fit.difference))
        case FitStatus.OVER:
            st.warning(t("fit_over", n=fit.difference))
    mode = st.radio(
        t("fit_mode"),
        ["days", "quality"],
        format_func=lambda value: t(f"fit_mode_{value}"),
        horizontal=True,
        key=lk(f"{key}_mode"),
    )
    if mode == "days":
        render_fit_by_days(pipe, key)
    else:
        render_fit_by_quality(pipe, fit, key)
    undo = st.session_state.get("fit_undo")
    if undo and st.button(t("fit_undo"), key=f"{key}_undo"):
        pipe.release_selection(undo)
        st.session_state["fit_undo"] = []
        flash(t("fit_undone", n=len(undo)))
        st.rerun()


def render_fit_by_days(pipe: Pipeline, key: str) -> None:
    """One row per day (or per part of a day): photos now and how many to keep."""
    by = GroupBy(
        st.radio(
            t("fit_unit"),
            [unit.value for unit in GroupBy],
            format_func=lambda value: t(f"fit_unit_{value}"),
            horizontal=True,
            key=lk(f"{key}_unit"),
        )
    )
    st.caption(t("fit_days_help"))
    units = pipe.unit_overview(by)
    suggested = pipe.suggested_quotas(by)
    head = st.columns([4, 2, 2, 2])
    heads = ("day_col" if by is GroupBy.DAY else "event_col", "day_now", "day_max", "day_keep")
    for column, label in zip(head, heads, strict=True):
        column.markdown(f"**{t(label)}**")
    for info in units:
        name, now, most, keep = st.columns([4, 2, 2, 2])
        name.write(
            day_label(date.fromisoformat(info.key), lang())
            if by is GroupBy.DAY
            else event_label(info.title, lang())
        )
        now.write(str(info.kept))
        most.write(str(info.available))
        keep.number_input(
            t("day_keep"),
            0,
            max(info.available, 0),
            min(suggested.get(info.key, info.kept), info.available),
            key=f"{key}_{by.value}_{info.key}",
            label_visibility="collapsed",
        )
    quotas = {
        info.key: int(st.session_state.get(f"{key}_{by.value}_{info.key}", info.kept))
        for info in units
    }
    st.markdown(t("day_total", total=sum(quotas.values()), target=suggested_total(pipe)))
    if st.button(t("day_apply"), type="primary", key=f"{key}_apply_units"):
        st.session_state["fit_undo"] = pipe.apply_quotas(quotas, by)
        for info in units:
            st.session_state.pop(f"{key}_{by.value}_{info.key}", None)
        flash(t("fit_done", n=len(st.session_state["fit_undo"])))
        st.rerun()
    st.caption(t("fit_note"))


def suggested_total(pipe: Pipeline) -> int:
    """The number of photos the plan asks for."""
    goal = pipe.album_goal
    return goal.target_photos if goal else 0


def render_fit_by_quality(pipe: Pipeline, fit: AlbumFit, key: str) -> None:
    """The photos the program suggests to add or drop, each with its own button."""
    additions, removals = pipe.fit_suggestions()
    chosen = additions or removals
    if not chosen or fit.status is FitStatus.FIT:
        st.info(t("fit_nothing"))
        return
    label = t("fit_add_btn" if additions else "fit_remove_btn", n=len(chosen))
    if st.button(label, key=f"{key}_fit", type="primary"):
        st.session_state["fit_undo"] = pipe.fit_to_goal()
        flash(t("fit_done", n=len(st.session_state["fit_undo"])))
        st.rerun()
    render_suggestions(chosen, adding=bool(additions), key=key)
    st.caption(t("fit_note"))


def render_album_tab(pipe: Pipeline) -> None:
    """Tab 3: one-click album generation and the per-event wizard."""
    intro(t("album_intro"))
    keepers = pipe.keepers()
    if not keepers:
        st.info(t("no_keepers"))
        return

    left, right = st.columns(2)
    max_per_page = left.slider(
        t("max_page"),
        1,
        MAX_PHOTOS_PER_PAGE,
        4,
        key="album_max_per_page",
        help=t("max_page_help"),
    )
    chapter_breaks = right.checkbox(
        t("chapter_breaks"),
        value=True,
        key="album_chapter_breaks",
        help=t("chapter_breaks_help"),
    )

    st.subheader(t("autopilot"))
    st.caption(t("autopilot_text", n=len(keepers)))
    if st.button(t("autopilot_btn"), type="primary"):
        pages = pipe.generate_album(max_per_page, chapter_breaks)
        st.session_state["page_number"] = 1
        flash(t("album_built", n=len(pages)))
        st.rerun()

    total_pages = len(pipe.state.pages)
    if total_pages:
        unused = len(pipe.unused_keepers())
        st.success(
            t("album_status", n=total_pages)
            + (t("album_unplaced", n=unused) if unused else t("album_all_placed"))
        )

    st.divider()
    st.subheader(t("wizard"))
    st.caption(t("wizard_text"))
    built = pipe.chapters_built()
    clusters = [c for c in pipe.state.clusters if pipe.keepers(c.cluster_id)]
    pages_per_cluster: dict[str, int] = {}
    for page in pipe.state.pages:
        if page.cluster_id:
            pages_per_cluster[page.cluster_id] = pages_per_cluster.get(page.cluster_id, 0) + 1

    st.dataframe(
        [
            {
                t("col_chapter"): event_label(cluster.title, lang()),
                t("col_from"): f"{cluster.start:%Y-%m-%d %H:%M}",
                t("col_to"): f"{cluster.end:%H:%M}",
                t("col_keepers"): len(pipe.keepers(cluster.cluster_id)),
                t("col_pages"): pages_per_cluster.get(cluster.cluster_id, 0),
                t("col_status"): t("built") if cluster.cluster_id in built else t("not_built"),
            }
            for cluster in clusters
        ],
        width="stretch",
        hide_index=True,
    )

    pending = [c for c in clusters if c.cluster_id not in built]
    cols = st.columns([2, 1, 1, 1])
    chosen = cols[0].selectbox(
        t("col_chapter"),
        [c.cluster_id for c in clusters],
        format_func=lambda cid: event_label(
            next(c.title for c in clusters if c.cluster_id == cid), lang()
        ),
        key=lk("wizard_chapter"),
        label_visibility="collapsed",
    )
    if cols[1].button(t("build_this"), width="stretch"):
        pages = pipe.generate_chapter(chosen, max_per_page)
        flash(t("chapter_flash", name=event_label(chosen, lang()), n=len(pages)))
        st.rerun()
    if cols[2].button(t("build_next"), width="stretch", disabled=not pending):
        pages = pipe.generate_chapter(pending[0].cluster_id, max_per_page)
        flash(t("chapter_flash", name=event_label(pending[0].title, lang()), n=len(pages)))
        st.rerun()
    if cols[3].button(t("clear_album"), width="stretch", disabled=not pipe.state.pages):
        pipe.clear_album()
        flash(t("album_cleared"), "info")
        st.rerun()


# ------------------------------------------------------------- tab 4: studio


def export_options() -> ExportOptions:
    """Read the export settings from the studio widgets."""
    return ExportOptions(
        title=st.session_state.get("export_title") or t("default_title"),
        page_size=PageSize(st.session_state.get(lk("export_page_size"), PageSize.A4_LANDSCAPE)),
        embed_images=st.session_state.get("export_embed", True),
        crop_to_fill=st.session_state.get("export_crop", True),
        include_cover=st.session_state.get("export_cover", True),
        print_dpi=int(st.session_state.get("export_dpi", 300)),
        captions=st.session_state.get("export_captions", False),
        quality_badges=st.session_state.get("export_badges", False),
        spreads=st.session_state.get("export_spreads", False),
        lone_first=st.session_state.get("export_lone_first", True),
        lone_last=st.session_state.get("export_lone_last", False),
        language=lang(),
    )


def on_template_change(page_id: str, key: str) -> None:
    """Callback: switch the layout template of a page."""
    try:
        pipeline().set_page_template(page_id, LayoutTemplate(st.session_state[key]))
    except ValueError as exc:
        flash(translate_error(exc), "error")


def on_page_action(action: str, page_id: str, photo_id: str = "", offset: int = 0) -> None:
    """Callback: dispatch a studio editing action to the pipeline."""
    pipe = pipeline()
    try:
        match action:
            case "reorder":
                pipe.reorder_photo(page_id, photo_id, offset)
            case "remove":
                pipe.remove_photo_from_page(page_id, photo_id)
            case "add":
                pipe.add_photo_to_page(page_id, photo_id)
            case "move":
                pipe.move_photo(photo_id, page_id)
            case "new_page":
                pipe.add_page(photo_id, after_page_id=page_id)
                st.session_state["page_number"] = pipe.page_index(page_id) + 2
            case "delete_page":
                pipe.delete_page(page_id)
            case "move_page":
                pipe.move_page(page_id, offset)
                st.session_state["page_number"] = pipe.page_index(page_id) + 1
            case "auto_template":
                pipe.reset_page_template(page_id)
    except (ValueError, KeyError) as exc:
        flash(translate_error(exc), "error")


def on_step_page(offset: int) -> None:
    """Callback: go to the previous or next page."""
    st.session_state["page_number"] = st.session_state.get("page_number", 1) + offset


def render_studio_tab(pipe: Pipeline) -> None:
    """Tab 4: page-by-page editor and print export."""
    pages = pipe.state.pages
    if not pages:
        st.info(t("studio_empty"))
        return

    page_count = len(pages)
    number = min(max(st.session_state.get("page_number", 1), 1), page_count)
    st.session_state["page_number"] = number

    nav = st.columns([1, 2, 1, 4])
    nav[0].button(
        t("prev"), on_click=on_step_page, args=(-1,), disabled=number <= 1, width="stretch"
    )
    nav[1].number_input(
        t("page"), 1, page_count, key="page_number", step=1, label_visibility="collapsed"
    )
    nav[2].button(
        t("next"), on_click=on_step_page, args=(1,), disabled=number >= page_count, width="stretch"
    )
    page = pages[number - 1]
    nav[3].markdown(
        t("page_x_of", n=number, total=page_count, template=template_name(page.template))
        + (
            t("chapter_tag", name=f"`{event_label(page.cluster_id, lang())}`")
            if page.cluster_id
            else ""
        )
    )

    preview_col, edit_col = st.columns([3, 2])
    with preview_col:
        html = pipe.render_page_preview(page.page_id, export_options(), thumbnails().data_uri)
        components.html(html, height=470, scrolling=False)

    with edit_col:
        options = compatible_templates(len(page.photo_ids))
        template_key = lk(f"template_{page.page_id}")
        st.session_state[template_key] = page.template.value
        st.selectbox(
            t("layout"),
            [template.value for template in options],
            key=template_key,
            format_func=lambda value: template_name(LayoutTemplate(value)),
            on_change=on_template_change,
            args=(page.page_id, template_key),
            help=t("layout_help"),
        )
        st.button(
            t("auto_layout"),
            on_click=on_page_action,
            args=("auto_template", page.page_id),
            disabled=not page.template_locked,
            width="stretch",
        )
        cols = st.columns(3)
        cols[0].button(
            t("page_earlier"),
            on_click=on_page_action,
            args=("move_page", page.page_id),
            kwargs={"offset": -1},
            disabled=number <= 1,
            width="stretch",
        )
        cols[1].button(
            t("page_later"),
            on_click=on_page_action,
            args=("move_page", page.page_id),
            kwargs={"offset": 1},
            disabled=number >= page_count,
            width="stretch",
        )
        cols[2].button(
            t("delete_page"),
            on_click=on_page_action,
            args=("delete_page", page.page_id),
            width="stretch",
            help=t("delete_page_help"),
        )

    st.markdown(f"##### {t('photos_on_page')}")
    other_pages = {
        t("page_n", n=index): other.page_id
        for index, other in enumerate(pages, start=1)
        if other.page_id != page.page_id and len(other.photo_ids) < MAX_PHOTOS_PER_PAGE
    }
    for slot, photo_id in enumerate(page.photo_ids):
        photo = pipe.state.photos[photo_id]
        row = st.columns([1, 3, 1, 1, 2, 1, 1])
        thumb = thumbnails().path_for(photo)
        if thumb is not None:
            row[0].image(str(thumb), width="stretch")
        row[1].markdown(
            f"**{t('slot', n=slot + 1)}** · {ltr(photo.name)}  \n"
            f"{stars_text(photo.star_rating)} · {scene_name(photo.scene)} · "
            f"{shape_name(photo.orientation)} · {print_size_text(photo)}",
            unsafe_allow_html=True,
        )
        row[2].button(
            t("earlier"),
            key=f"up_{photo_id}",
            on_click=on_page_action,
            args=("reorder", page.page_id, photo_id, -1),
            disabled=slot == 0,
            width="stretch",
        )
        row[3].button(
            t("later"),
            key=f"down_{photo_id}",
            on_click=on_page_action,
            args=("reorder", page.page_id, photo_id, 1),
            disabled=slot == len(page.photo_ids) - 1,
            width="stretch",
        )
        target_label = row[4].selectbox(
            t("move_to"),
            list(other_pages) or [t("no_free_page")],
            key=lk(f"target_{photo_id}"),
            label_visibility="collapsed",
        )
        row[5].button(
            t("move"),
            key=f"move_{photo_id}",
            on_click=on_page_action,
            args=("move", other_pages.get(target_label, ""), photo_id),
            disabled=not other_pages,
            width="stretch",
        )
        row[6].button(
            t("remove"),
            key=f"remove_{photo_id}",
            on_click=on_page_action,
            args=("remove", page.page_id, photo_id),
            width="stretch",
        )

    unused = pipe.unused_keepers()
    st.markdown(f"##### {t('unused', n=len(unused))}")
    if unused:
        by_id = {photo.photo_id: photo for photo in unused}
        pool = st.columns([1, 3, 2, 2])
        chosen = pool[1].selectbox(
            t("pool_photo"),
            list(by_id),
            format_func=lambda pid: " · ".join(
                (by_id[pid].name, stars_text(by_id[pid].star_rating), scene_name(by_id[pid].scene))
            ),
            key=lk("pool_choice"),
            label_visibility="collapsed",
        )
        thumb = thumbnails().path_for(by_id[chosen])
        if thumb is not None:
            pool[0].image(str(thumb), width="stretch")
        pool[2].button(
            t("add_here"),
            on_click=on_page_action,
            args=("add", page.page_id, chosen),
            disabled=len(page.photo_ids) >= MAX_PHOTOS_PER_PAGE,
            width="stretch",
        )
        pool[3].button(
            t("new_page_after"),
            on_click=on_page_action,
            args=("new_page", page.page_id, chosen),
            width="stretch",
        )
    else:
        st.caption(t("all_placed"))

    st.divider()
    render_export_section(pipe)


def render_print_quality(pipe: Pipeline) -> None:
    """Summarise print resolution per photo and list the ones that are too small."""
    if not pipe.state.pages:
        return
    report = pipe.print_quality_report(export_options())
    counts = {level: sum(1 for item in report if item.level == level) for level in PrintLevel}
    cols = st.columns(3)
    cols[0].metric(t("quality_excellent"), counts[PrintLevel.EXCELLENT])
    cols[1].metric(t("quality_good"), counts[PrintLevel.GOOD])
    cols[2].metric(t("quality_low"), counts[PrintLevel.LOW])
    low = [item for item in report if item.level == PrintLevel.LOW]
    if low:
        with st.expander(t("quality_low_list", n=len(low))):
            for item in low:
                st.write(t("quality_row", page=item.page, name=item.name, dpi=round(item.dpi)))


def render_export_section(pipe: Pipeline) -> None:
    """Export settings and the print-ready HTML export button."""
    st.subheader(t("export_header"))
    cols = st.columns([2, 2, 2])
    cols[0].text_input(
        t("album_title"), value=pipe.album_title or t("default_title"), key="export_title"
    )
    cols[1].selectbox(
        t("page_format"),
        [size.value for size in PageSize],
        format_func=lambda value: t(f"size_{value}"),
        key=lk("export_page_size"),
    )
    cols[2].text_input(
        t("file_name"), value=album_file_name(pipe.album_title), key="export_filename"
    )
    toggles = st.columns(3)
    toggles[0].checkbox(t("embed"), value=True, key="export_embed", help=t("embed_help"))
    toggles[1].checkbox(t("crop"), value=True, key="export_crop", help=t("crop_help"))
    toggles[2].checkbox(t("cover"), value=True, key="export_cover")
    extras = st.columns(3)
    extras[0].selectbox(t("print_dpi"), [300, 150], key="export_dpi", help=t("print_dpi_help"))
    extras[1].checkbox(t("captions"), value=False, key="export_captions")
    extras[2].checkbox(t("badges"), value=False, key="export_badges", help=t("badges_help"))

    spread_cols = st.columns(3)
    spreads = spread_cols[0].checkbox(
        t("spreads"), value=False, key="export_spreads", help=t("spreads_help")
    )
    spread_cols[1].checkbox(
        t("lone_first"), value=True, key="export_lone_first", disabled=not spreads
    )
    spread_cols[2].checkbox(
        t("lone_last"), value=False, key="export_lone_last", disabled=not spreads
    )

    render_print_quality(pipe)

    if st.button(t("export_btn"), type="primary"):
        name = Path(st.session_state["export_filename"].strip() or DEFAULT_ALBUM_FILENAME).name
        if not name.lower().endswith((".html", ".htm")):
            name += ".html"
        with st.spinner(t("rendering")):
            try:
                output = pipe.export_album(export_options(), pipe.root / name)
            except (ValueError, OSError) as exc:
                st.error(t("export_failed", error=translate_error(exc)))
                return
        st.session_state["export_path"] = str(output)

    if st.button(t("export_portable_btn"), help=t("export_portable_help")):
        with st.spinner(t("rendering")):
            try:
                portable = pipe.export_portable(export_options())
            except (ValueError, OSError) as exc:
                st.error(t("export_failed", error=translate_error(exc)))
                return
        st.session_state["portable_path"] = str(portable.parent)
    if st.session_state.get("portable_path"):
        st.success(t("portable_saved", path=st.session_state["portable_path"]))

    exported = st.session_state.get("export_path")
    if exported and Path(exported).is_file():
        size_mb = Path(exported).stat().st_size / 1_048_576
        st.success(t("export_saved", path=exported, mb=f"{size_mb:.1f}"))
        st.caption(t("export_tip"))
        st.download_button(
            t("download_copy"),
            data=Path(exported).read_bytes(),
            file_name=Path(exported).name,
            mime="text/html",
        )


# ---------------------------------------------------------------------- main


GOOGLE_TAKEOUT_URL = "https://takeout.google.com"
GOOGLE_PHOTOS_URL = "https://photos.google.com"


def render_gphotos_wizard() -> None:
    """The step-by-step window: one short step per tab, with links to Google."""
    links = {
        0: [("gp_open_photos", GOOGLE_PHOTOS_URL), ("gp_open_takeout", GOOGLE_TAKEOUT_URL)],
        1: [("gp_open_photos", GOOGLE_PHOTOS_URL)],
        2: [("gp_open_takeout", GOOGLE_TAKEOUT_URL)],
    }
    labels = [t(f"gp_tab_{number}") for number in range(1, 6)]
    for index, tab in enumerate(st.tabs(labels)):
        with tab:
            st.markdown(t(f"gp_{index + 1}"))
            for label, url in links.get(index, []):
                st.link_button(t(label), url, type="primary")
                st.code(url, language=None)
            if index in links:
                st.caption(t("gp_copy"))


def open_gphotos_wizard() -> None:
    """Open the Google Photos window."""
    st.dialog(t("gphotos_title"), width="large")(render_gphotos_wizard)()


def render_gphotos_button(where: str) -> None:
    """A button that opens the Google Photos window (``where`` keeps widget keys unique)."""
    if st.button(t("gphotos_btn"), key=f"gphotos_{where}_{lang()}"):
        open_gphotos_wizard()


def render_welcome() -> None:
    """Landing view shown before a folder is opened."""
    st.markdown(hero_html(t("tagline")), unsafe_allow_html=True)
    intro(t("welcome"))
    st.markdown(
        steps_html([(t(f"step{n}_t"), t(f"step{n}_d")) for n in range(1, 5)]),
        unsafe_allow_html=True,
    )
    render_gphotos_button("welcome")
    with st.expander(t("guide_title")):
        st.markdown(t("guide"))


def main() -> None:
    """Application entry point."""
    st.set_page_config(page_title="PhotoSeder", layout="wide")
    st.session_state.setdefault("lang", DEFAULT_LANGUAGE)
    st.markdown(BASE_CSS, unsafe_allow_html=True)
    render_sidebar()
    inject_direction()

    pipe = pipeline()
    if pipe is None:
        render_welcome()
        return

    st.markdown(hero_html(t("tagline"), str(pipe.root)), unsafe_allow_html=True)
    show_flashes()

    if not pipe.state.photos:
        st.warning(t("no_photos"))
        if pipe.state.unreadable:
            st.write(pipe.state.unreadable)
        return

    render_progress(pipe)
    plan, fit, cull, organize, album, studio, guide = st.tabs(
        [
            t("tab_plan"),
            t("tab_fit"),
            t("tab_cull"),
            t("tab_organize"),
            t("tab_album"),
            t("tab_studio"),
            t("tab_guide"),
        ]
    )
    with plan:
        render_plan_tab(pipe)
    with fit:
        render_fit_tab(pipe)
    with cull:
        render_goal_banner(pipe)
        render_cull_tab(pipe)
    with organize:
        render_organize_tab(pipe)
    with album:
        render_album_tab(pipe)
    with studio:
        render_studio_tab(pipe)
    with guide:
        st.markdown(t("guide"))


main()
