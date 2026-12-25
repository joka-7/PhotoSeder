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
import os
import re
import sys
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import streamlit as st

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
    AlbumPage,
    AnalysisConfig,
    FileTransaction,
    OperationBatch,
    OrganizeOptions,
    PhotoItem,
)
from photoseder.orchestrator.pipeline import (  # noqa: E402
    DEFAULT_ALBUM_FILENAME,
    FIT_REJECTION_REASON,
    GroupBy,
    Pipeline,
    ScanReport,
)
from photoseder.services.album_planner import (  # noqa: E402
    MAX_ALBUM_PAGES,
    AlbumFit,
    FitStatus,
)
from photoseder.services.browser import BrowserNotFoundError  # noqa: E402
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
from photoseder.services.thumbnails import (  # noqa: E402
    LARGE_EDGE,
    SMALL_EDGE,
    ThumbnailCache,
    jpeg_data_uri,
)
from photoseder.ui import jobs  # noqa: E402
from photoseder.ui.arranger import arrange_photos  # noqa: E402
from photoseder.ui.guide import (  # noqa: E402
    STEP_NAMES,
    TOUR_SLIDES,
    GuideStep,
    StepState,
    card_html,
    help_html,
    questions,
    remember_tour,
    slide_html,
    step_states,
    tour_seen,
)
from photoseder.ui.i18n import DEFAULT_LANGUAGE, EN, LANGUAGES, translate  # noqa: E402
from photoseder.ui.jobs import Job  # noqa: E402
from photoseder.ui.picker import pick_photos  # noqa: E402
from photoseder.ui.style import (  # noqa: E402
    BASE_CSS,
    LOGO_PATH,
    hero_html,
    kpi_html,
    pill_html,
)

GALLERY_COLUMNS = 4
BLEED_MM = 3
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

_NORMAL = AnalysisConfig()
#: How strict the culling is: ``blur_threshold, reject_threshold, exposure_gate``.
STRICTNESS: dict[str, tuple[float, float, float]] = {
    "lenient": (50.0, 0.30, 0.30),
    "normal": (_NORMAL.blur_threshold, _NORMAL.reject_threshold, _NORMAL.exposure_gate),
    "strict": (160.0, 0.50, 0.50),
}
CUSTOM_STRICTNESS = "custom"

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
[class*="st-key-guide_search"] input[type="text"] { direction: rtl; }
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


def pages_text(count: int) -> str:
    """``one page`` / ``5 pages`` in the active language."""
    return t("page_one") if count == 1 else t("page_many", n=count)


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
    if reason == FIT_REJECTION_REASON:
        return t("reason_fitted")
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
    """Thumbnail cache of the opened folder."""
    return st.session_state["thumbnails"]


def small_thumbnails() -> ThumbnailCache:
    """Cache of the small pictures shown in rows."""
    return st.session_state["small_thumbnails"]


def photo_row_html(photos: list[PhotoItem], more: int = 0, look: str = "ps-row") -> str:
    """Small pictures side by side, and how many are not shown."""
    images = "".join(
        f'<img src="{small_thumbnails().data_uri(photo)}" alt="{html.escape(photo.name)}" '
        f'title="{html.escape(photo.name)}">'
        for photo in photos
    )
    rest = f"<span>+{more:,}</span>" if more > 0 else ""
    return f'<div class="{look}">{images}{rest}</div>'


def flash(message: str, kind: str = "success") -> None:
    """Queue a message for the next rerun (see :func:`show_flashes`)."""
    st.session_state.setdefault("flash", []).append((kind, message))


def show_flashes() -> None:
    """Display and clear queued messages.

    The messages are drawn inside a container that is created on every run,
    whether or not there is anything to show. That keeps the position of the
    elements below it (notably the tab bar) stable, so Streamlit does not
    reset the active tab when a message appears or disappears.

    Good news appears once, as a toast that is visible wherever the page is
    scrolled. Warnings and errors stay on the page until the next action.
    """
    area = st.container()
    for kind, message in st.session_state.pop("flash", []):
        if kind in ("success", "info"):
            st.toast(message, duration="long")
        else:
            getattr(area, kind)(message)


def confirm(title: str, text: str, button: str, action: Callable[[], None]) -> None:
    """Ask before doing something that changes files or replaces work.

    ``action`` runs once for every time the question was opened, however often
    the button is pressed.
    """
    st.session_state["question_open"] = True

    @st.dialog(title)
    def ask() -> None:
        st.markdown(text)
        yes, no = st.columns(2)
        agreed = yes.button(button, type="primary", width="stretch", key="confirm_yes")
        if agreed and st.session_state.pop("question_open", False):
            try:
                action()
            except (OSError, ValueError) as exc:
                flash(t("action_failed", error=translate_error(exc)), "error")
        if no.button(t("cancel"), width="stretch", key="confirm_no") or agreed:
            st.rerun()

    ask()


# ----------------------------------------------------------------- long work


#: Widgets that are not drawn while a job runs, whose value has to survive it.
KEPT_WIDGETS = ("gallery_", "export_")


def start_job(
    title: str,
    work: Callable[[Job], Any],
    on_done: Callable[[Any], None],
    *,
    on_error: Callable[[Exception], None] | None = None,
    can_stop: bool = False,
) -> None:
    """Begin long work outside the page; the page then shows how far it is.

    Nothing happens when something is running already.
    """
    if st.session_state.get("job") is not None:
        return
    warmer = st.session_state.pop("warmer", None)
    if warmer is not None:
        warmer.stopping = True  # it reads the photo files
    st.session_state["job"] = Job(
        title, work, on_done, on_error=on_error, can_stop=can_stop
    ).start()


def finish_job() -> bool:
    """Take over the outcome of the running job; ``False`` while it still runs."""
    job: Job | None = st.session_state.get("job")
    if job is None:
        return True
    if not job.wait(jobs.GRACE_SECONDS):
        for key in list(st.session_state):
            if str(key).startswith(KEPT_WIDGETS) and str(key) != "export_path":
                st.session_state[key] = st.session_state[key]
        render_job(job)
        return False
    del st.session_state["job"]
    if pipeline() is not None:
        st.session_state["folder_text"] = str(pipeline().root)
    if job.error is None:
        job.on_done(job.result)
    elif job.on_error is not None:
        job.on_error(job.error)
    else:
        flash(t("action_failed", error=translate_error(job.error)), "error")
    warm_thumbnails()
    return True


def on_stop_job() -> None:
    """Callback: ask the running job to stop after the current file."""
    job = st.session_state.get("job")
    if job is not None:
        job.stopping = True


def render_job(job: Job) -> None:
    """The only thing on the screen while a job runs."""
    st.markdown(hero_html(t("tagline")), unsafe_allow_html=True)

    @st.fragment(run_every=0.5)
    def watch() -> None:
        if not job.running:
            st.rerun()
        with st.container(border=True, key="ps_job"):
            st.subheader(job.title)
            if job.total:
                text = t("job_count", done=f"{job.done:,}", total=f"{job.total:,}")
                left = job.seconds_left
                if left is not None:
                    text += " · " + (
                        t("job_minutes", n=round(left / 60)) if left > 90 else t("job_soon")
                    )
                st.progress(min(job.done / job.total, 1.0), text=text)
                st.caption(ltr(html.escape(job.item)), unsafe_allow_html=True)
            else:
                st.progress(0.0, text=t("job_starting"))
            st.info(t("job_wait"))
            if job.can_stop:
                st.button(
                    t("job_stopping" if job.stopping else "job_stop"),
                    key="job_stop",
                    on_click=on_stop_job,
                    disabled=job.stopping,
                )

    watch()


def warm_thumbnails() -> None:
    """Prepare the small pictures in the background, so the rows appear at once."""
    pipe = pipeline()
    if pipe is None or not pipe.state.photos or "warmer" in st.session_state:
        return
    small = small_thumbnails()
    photos = sorted(pipe.state.chronological(), key=lambda p: not p.is_selected)

    def work(job: Job) -> None:
        for photo in photos:
            if job.stopping:
                return
            small.path_for(photo)

    st.session_state["warmer"] = Job("", work, lambda _: None).start()


#: What a page works on, kept so that a page that was reloaded goes on with it.
PAGE_KEYS = (
    "pipeline",
    "thumbnails",
    "small_thumbnails",
    "large_images",
    "home_root",
    "job",
    "warmer",
    "open_tab",
    "tour_open",
)


def restore_page() -> None:
    """After a reload (or a lost connection), go on with the same folder and job."""
    if "page_token" in st.session_state:
        return
    kept = jobs.recall(st.query_params.get("page"))
    if kept is None:
        return
    for key, value in kept.items():
        st.session_state.setdefault(key, value)
    if pipeline() is not None:
        st.session_state.setdefault("folder_text", str(pipeline().root))
    st.session_state["page_token"] = st.query_params["page"]


def remember_page() -> None:
    """Keep what this page works on, for :func:`restore_page`."""
    page = {key: st.session_state[key] for key in PAGE_KEYS if key in st.session_state}
    if "pipeline" not in page:
        return
    page["lang_kept"] = lang()
    token = jobs.remember(st.session_state.get("page_token"), page)
    if st.session_state.get("page_token") != token:
        st.session_state["page_token"] = token
        st.query_params["page"] = token


def on_undo_edit() -> None:
    """Callback: undo the last keep/reject decision or album edit."""
    if pipeline().undo_edit():
        flash(t("edit_undone"))


def render_undo_edit(where: str) -> None:
    """Button that undoes the last decision or page edit."""
    st.button(
        t("undo_edit"),
        key=f"undo_edit_{where}",
        icon=":material/undo:",
        on_click=on_undo_edit,
        disabled=not pipeline().can_undo_edit(),
        help=t("undo_edit_help"),
    )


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
    if st.session_state.get("job") is not None:
        return
    try:
        pipe = Pipeline(Path(folder_text))
    except (NotADirectoryError, OSError) as exc:
        st.sidebar.error(t("cannot_open", error=exc))
        return

    st.session_state["pipeline"] = pipe
    st.session_state["thumbnails"] = ThumbnailCache(pipe.root)
    st.session_state["small_thumbnails"] = ThumbnailCache(
        pipe.root, SMALL_EDGE, "small", source=st.session_state["thumbnails"]
    )
    st.session_state["large_images"] = ThumbnailCache(pipe.root, LARGE_EDGE, "large")
    for key in ("export_path", "portable_path", "pdf_path", "fit_undo"):
        st.session_state.pop(key, None)
    if home or "home_root" not in st.session_state:
        st.session_state["home_root"] = str(pipe.root)
    for key in ("files_result", "page_number", "gallery_page", "metadata_report", "folders_shown"):
        st.session_state.pop(key, None)
    start_job(
        t("job_scan"),
        lambda job: pipe.scan_and_analyze(job.progress, from_scratch=from_scratch),
        report_scan,
        on_error=lambda exc: flash(t("cannot_open", error=exc), "error"),
    )
    st.rerun()


def report_scan(result: ScanReport) -> None:
    """Say what a finished scan found."""
    total = result.analyzed + result.cached
    if result.forced:
        flash(t("scan_scratch", n=total))
    elif result.reanalyzed_all:
        flash(t("scan_reread"))
    elif result.analyzed:
        flash(t("scan_changes", new=result.analyzed, same=result.cached))
    else:
        flash(t("scan_nochange", n=total))
    if result.synced:
        flash(t("scan_synced", n=result.synced))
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


def current_strictness(config: AnalysisConfig) -> str:
    """Name of the preset the settings match, or ``custom``."""
    values = (config.blur_threshold, config.reject_threshold, config.exposure_gate)
    return next((name for name, preset in STRICTNESS.items() if preset == values), "custom")


def set_strictness(name: str) -> None:
    """Callback: move the three quality sliders to a preset."""
    if name not in STRICTNESS:
        return
    key = f"{lk('cfg')}_{pipeline().root}"
    blur, reject, exposure = STRICTNESS[name]
    st.session_state[f"{key}_blur"] = int(blur)
    st.session_state[f"{key}_reject"] = reject
    st.session_state[f"{key}_exposure"] = exposure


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
    if reopening and st.sidebar.button(
        t("rescan_scratch"), width="stretch", help=t("rescan_scratch_help")
    ):
        open_folder(folder_text, from_scratch=True)

    pipe = pipeline()
    if pipe is None:
        return

    render_folder_navigation(pipe)

    key = f"{lk('cfg')}_{pipe.root}"  # each folder keeps its own sliders
    if pipe.refresh():  # another window saved this folder: show what it chose
        for name in [n for n in st.session_state if str(n).startswith(key)]:
            del st.session_state[name]
        flash(t("reloaded"), "info")
    config = pipe.state.config
    st.sidebar.subheader(t("settings_title"))
    st.sidebar.caption(t("settings_intro"))
    # These three are also set by the presets, so their value lives in the session.
    st.session_state.setdefault(f"{key}_blur", int(config.blur_threshold))
    st.session_state.setdefault(f"{key}_reject", float(config.reject_threshold))
    st.session_state.setdefault(f"{key}_exposure", float(config.exposure_gate))
    level = current_strictness(
        dataclasses.replace(
            config,
            blur_threshold=float(st.session_state[f"{key}_blur"]),
            reject_threshold=st.session_state[f"{key}_reject"],
            exposure_gate=st.session_state[f"{key}_exposure"],
        )
    )
    st.session_state[f"{key}_level"] = level
    st.sidebar.radio(
        t("strictness"),
        [*STRICTNESS, *([CUSTOM_STRICTNESS] if level == CUSTOM_STRICTNESS else [])],
        format_func=lambda name: t(f"strict_{name}"),
        key=f"{key}_level",
        horizontal=True,
        help=t("strictness_help"),
        on_change=lambda: set_strictness(st.session_state[f"{key}_level"]),
    )
    side = st.sidebar.expander(t("advanced"))
    side.markdown(f"**{t('quality_section')}**")
    blur = side.slider(
        t("blur"),
        20,
        400,
        step=10,
        help=t("blur_help"),
        key=f"{key}_blur",
    )
    reject = side.slider(
        t("reject_score"),
        0.20,
        0.70,
        step=0.01,
        help=t("reject_score_help"),
        key=f"{key}_reject",
    )
    exposure_gate = side.slider(
        t("exposure_gate"),
        0.10,
        0.70,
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
        st.session_state.pop("gallery_page", None)
        st.session_state["last_rescore"] = t(
            "settings_last", out=report.newly_rejected, back=report.newly_kept
        )
    stats = pipe.stats()
    st.sidebar.info(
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
        f'<span style="background:{"#c0392b" if p.is_serious else "#b45309"};color:#fff;'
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
            status = pill_html(t("kept_restored") if photo.is_pinned else t("kept"), "ok")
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

        if (
            not photo.is_selected
            and photo.burst_id is not None
            and pipeline().burst_winner(photo.photo_id) is not None
            and st.button(t("compare_btn"), key=f"compare_{photo.photo_id}", width="stretch")
        ):
            open_comparison(photo.photo_id)

        with st.popover(t("details"), width="stretch"):
            render_photo_details(photo)


def render_photo_details(photo: PhotoItem) -> None:
    """What stands behind a card: pin, type, stars and the measurements."""
    metrics = photo.metrics
    if photo.is_selected and not photo.is_pinned:
        st.button(
            t("pin_btn"),
            key=f"pin_{photo.photo_id}",
            on_click=on_toggle_selected,
            args=(photo.photo_id, True),
            help=t("pin_help"),
            width="stretch",
        )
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


def on_lenient() -> None:
    """Callback: switch to the lenient preset."""
    set_strictness("lenient")


def render_nothing_kept(pipe: Pipeline) -> None:
    """Say what to do when no photo (or almost none) passed the checks."""
    photos = pipe.state.photos.values()
    kept = sum(photo.is_selected for photo in photos)
    if kept > len(photos) // 10 or len(photos) < 5:
        return
    config = pipe.state.config
    reasons = Counter(
        problem
        for photo in photos
        if photo.rejection_category is RejectionCategory.QUALITY
        for problem in detect_problems(photo, config)
        if problem.is_serious
    )
    text = t("few_kept", kept=kept, total=len(photos))
    if reasons:
        problem, count = reasons.most_common(1)[0]
        text += " " + t("few_kept_reason", problem=t(f"prob_{problem.value}"), n=count)
    st.warning(text)
    if current_strictness(config) != "lenient":
        st.button(t("few_kept_btn"), type="primary", on_click=on_lenient)
    else:
        st.caption(t("few_kept_manual"))


def on_review(action: str) -> None:
    """Callback of the one-by-one window: decide on or step to a photo."""
    pipe = pipeline()
    ids: list[str] = st.session_state["review_ids"]
    index = st.session_state["review_index"]
    if action in ("keep", "reject") and index < len(ids):
        pipe.set_selected(ids[index], action == "keep")
        st.session_state["review_done"].append(index)
        index += 1
    elif action == "undo" and st.session_state["review_done"]:
        pipe.undo_edit()
        index = st.session_state["review_done"].pop()
    elif action in ("back", "forward"):
        index += 1 if action == "forward" else -1
    st.session_state["review_index"] = min(max(index, 0), len(ids))


def open_review(photo_ids: list[str]) -> None:
    """Open the window that shows one large photo at a time."""
    st.session_state["review_ids"] = photo_ids
    st.session_state["review_index"] = 0
    st.session_state["review_done"] = []
    st.dialog(t("review_title"), width="large", on_dismiss="rerun")(render_review)()


def render_review() -> None:
    """One large photo with keep / reject buttons that also answer to keys.

    The keys work only while this window is open. They are digits and arrows,
    which are the same on Hebrew and English keyboards.
    """
    pipe = pipeline()
    ids: list[str] = st.session_state["review_ids"]
    index = st.session_state["review_index"]
    photo = pipe.state.photos.get(ids[index]) if index < len(ids) else None
    forward_key, back_key = ("Left", "Right") if lang() == "he" else ("Right", "Left")

    st.progress(index / len(ids), text=t("review_progress", i=min(index + 1, len(ids)), n=len(ids)))
    choice = st.columns(5)
    buttons = (
        ("keep", "1", "primary", photo is None),
        ("reject", "2", "secondary", photo is None),
        ("undo", "3", "secondary", not st.session_state["review_done"]),
        ("back", back_key, "secondary", index == 0),
        ("forward", forward_key, "secondary", photo is None),
    )
    for column, (action, shortcut, kind, disabled) in zip(choice, buttons, strict=True):
        column.button(
            t(f"review_{action}"),
            key=f"review_{action}",
            shortcut=shortcut,
            type=kind,
            on_click=on_review,
            args=(action,),
            disabled=disabled,
            width="stretch",
        )
    if photo is None:
        st.success(t("review_end"))
        return
    if photo.is_selected:
        status = pill_html(t("kept"), "ok")
    else:
        status = pill_html(reason_text(photo), "bad")
    st.markdown(
        f'<div class="ps-meta">{status} {stars_text(photo.star_rating)} · '
        f"{ltr(html.escape(photo.name))} · {ltr(f'{photo.captured_at:%Y-%m-%d %H:%M}')}</div>",
        unsafe_allow_html=True,
    )
    picture = st.session_state["large_images"].path_for(photo)
    if picture is None:
        st.warning(t("preview_missing"))
    else:
        with st.container(height=560, border=False, horizontal_alignment="center"):
            st.image(str(picture), width=min(900, int(540 * photo.aspect_ratio)))


def render_cull_tab(pipe: Pipeline) -> None:
    """Tab 1: dashboard metrics and the interactive curation gallery."""
    tab_help("cull")
    render_nothing_kept(pipe)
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
    actions = st.columns([2, 2, 4])
    if actions[0].button(
        t("review_btn"),
        type="primary",
        icon=":material/slideshow:",
        help=t("review_help"),
        width="stretch",
    ):
        open_review([photo.photo_id for photo in photos])
    with actions[1]:
        render_undo_edit("cull")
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


def final_renames(plan: list[FileTransaction]) -> list[tuple[str, str]]:
    """``(name now, new name)`` per photo; a photo may move through a temporary name."""
    names: dict[str, tuple[str, str]] = {}
    for tx in plan:
        old = names[tx.photo_id][0] if tx.photo_id in names else Path(tx.source).name
        names[tx.photo_id] = (old, Path(tx.destination).name)
    return list(names.values())


def report_files(batch: OperationBatch | None) -> None:
    """Keep what a file action did, for the message on top of the tab."""
    if batch is None:
        return
    failed = [
        (Path(tx.source).name, tx.note) for tx in batch.transactions if not tx.executed and tx.note
    ]
    unfinished = pipeline().unfinished_files()
    left = unfinished[1] if unfinished else 0
    folders = {os.path.dirname(tx.destination) for tx in batch.transactions if tx.executed}
    if left:
        return  # the question what to do with the rest is on the screen
    st.session_state["files_result"] = {
        "kind": batch.mode.value,
        "files": len({tx.photo_id or tx.source for tx in batch.transactions if tx.executed}),
        "folders": len(folders),
        "where": str(pipeline().root),
        "failed": failed,
        "strategy": batch.strategy,
    }
    if failed:
        flash(t("files_some_failed", n=len(failed)), "warning")
    else:
        flash(t("files_done_short"))


def run_organization(
    strategy: OrganizationStrategy, mode: FileActionMode, options: OrganizeOptions
) -> None:
    """Move, copy or rename the files, outside the page."""
    pipe = pipeline()
    st.session_state.pop("files_result", None)
    start_job(
        t(f"job_{FileActionMode.MOVE.value if strategy in RENAMING else mode.value}"),
        lambda job: pipe.execute_organization(
            strategy, mode, options, job.progress, job.should_stop
        ),
        report_files,
        can_stop=True,
    )


RENAMING = (OrganizationStrategy.RENAME_BY_DATE,)


def on_resume_files() -> None:
    """Callback: finish the file action that was cut short."""
    pipe = pipeline()
    start_job(
        t("job_resume"),
        lambda job: pipe.resume_files(job.progress, job.should_stop),
        report_files,
        can_stop=True,
    )


def on_settle_files() -> None:
    """Callback: leave the file action that was cut short as it is."""
    pipeline().settle_files()
    flash(t("cut_left"), "info")


def on_undo_files() -> None:
    """Callback: take back the last file action."""
    pipe = pipeline()
    st.session_state.pop("files_result", None)
    start_job(t("job_undo"), lambda job: pipe.undo_last_organization(job.progress), report_undone)


def report_undone(batch: OperationBatch | None) -> None:
    """Say what undo brought back."""
    if batch is None:
        return
    stuck = batch.executed_count
    flash(
        t(
            "undone_flash",
            name=t(STRATEGY_KEYS[batch.strategy]),
            n=len(batch.transactions) - stuck,
            extra=t("undone_stuck", n=stuck) if stuck else "",
        ),
        "warning" if stuck else "success",
    )


def render_unfinished(pipe: Pipeline) -> None:
    """Say, on every tab, that a file action was cut short, and offer what to do."""
    unfinished = pipe.unfinished_files()
    if unfinished is None:
        return
    batch, left = unfinished
    total = len(batch.transactions)
    with st.container(border=True, key="ps_cut"):
        st.markdown(t("cut_text", done=f"{total - left:,}", total=f"{total:,}"))
        with st.container(horizontal=True):
            st.button(
                t("cut_resume", n=f"{left:,}"),
                key="cut_resume",
                type="primary",
                on_click=on_resume_files,
            )
            st.button(t("cut_undo"), key="cut_undo", on_click=on_undo_files)
            st.button(t("cut_leave"), key="cut_leave", on_click=on_settle_files)


def render_files_result(pipe: Pipeline) -> None:
    """What the last file action did, and the way back."""
    result = st.session_state.get("files_result")
    if result:
        renamed = result["strategy"] in RENAMING
        st.success(
            t(
                "files_renamed" if renamed else f"files_{result['kind']}",
                n=f"{result['files']:,}",
                folders=result["folders"],
                where=result["where"],
            )
        )
        if result["strategy"] is OrganizationStrategy.BY_DAY and not renamed:
            st.caption(t("files_next_day"))
        if result["failed"]:
            with st.expander(t("files_failed", n=len(result["failed"])), expanded=True):
                for name, note in result["failed"][:100]:
                    st.text(f"{name}: {note}")
    last = pipe.last_file_action()
    if last is None or pipe.unfinished_files() is not None:
        return
    with st.container(horizontal=True, vertical_alignment="center", key="ps_undo"):
        st.button(t("undo_btn"), key="undo_files", icon=":material/undo:", on_click=on_undo_files)
        st.caption(
            t(
                "undo_what",
                name=t(STRATEGY_KEYS[last.strategy]),
                n=f"{last.executed_count:,}",
                when=f"{last.created_at:%d/%m/%Y %H:%M}",
            )
        )


def render_rename_section(pipe: Pipeline) -> None:
    """Rename photos: one by one, or a whole group with a name and a running number."""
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
    plan = final_renames(pipe.preview_rename(names))
    if not plan:
        st.info(t("rename_same"))
        return
    st.markdown(t("rename_will", n=len(plan)))
    st.dataframe(
        [
            {
                t("rename_col_old"): old,
                t("rename_col_new"): new,
            }
            for old, new in plan[:200]
        ],
        width="stretch",
        hide_index=True,
    )
    if len(plan) > 200:
        st.caption(t("rename_more", n=len(plan) - 200))
    if st.button(t("rename_btn"), type="primary", key="rename_go"):

        def rename() -> None:
            st.session_state.pop("files_result", None)
            start_job(
                t("job_rename"), lambda job: pipe.rename_photos(names, job.progress), report_files
            )

        confirm(t("task_names_t"), t("confirm_rename", n=len(plan)), t("rename_btn"), rename)


#: The big choices of tab 2: name, icon and what they do (None: another choice follows).
FILE_TASKS: dict[str, tuple[str, OrganizationStrategy | None]] = {
    "day": (":material/calendar_month:", OrganizationStrategy.BY_DAY),
    "cull": (":material/move_to_inbox:", OrganizationStrategy.CULL_REJECTED),
    "names": (":material/edit:", None),
    "more": (":material/more_horiz:", None),
}
MORE_STRATEGIES = (
    OrganizationStrategy.BY_EVENT,
    OrganizationStrategy.BY_SCENE,
    OrganizationStrategy.BEST_OF_HEROES,
    OrganizationStrategy.BY_PAGE,
)
RATINGS_TASK = "ratings"
FOLDERS_SHOWN = 10
PHOTOS_PER_FOLDER = 8


def on_file_task(name: str) -> None:
    """Callback: choose what to do with the files."""
    st.session_state["file_task"] = name
    for key in ("files_result", "folders_shown"):
        st.session_state.pop(key, None)


def render_organize_tab(pipe: Pipeline) -> None:
    """Tab 2: folders and names. Choose a task, see the outcome, do it."""
    tab_help("organize")
    render_files_result(pipe)
    st.subheader(t("org_header"))
    chosen = st.session_state.get("file_task")
    for column, (name, (icon, _)) in zip(st.columns(4), FILE_TASKS.items(), strict=True):
        picked = name == chosen
        state = StepState.NOW if picked else StepState.LATER
        with column, st.container(border=True, height="stretch", key=f"ps_card_{state}_t_{name}"):
            st.markdown(f"#### {icon} {t(f'task_{name}_t')}")
            if chosen is None:  # afterwards the space belongs to the chosen task
                st.markdown(t(f"task_{name}_d"))
            st.button(
                t("task_picked" if picked else "task_pick"),
                help=None if chosen is None else t(f"task_{name}_d"),
                key=f"task_{name}",
                type="primary" if picked else "secondary",
                on_click=on_file_task,
                args=(name,),
                width="stretch",
            )
    if chosen is None:
        st.info(t("task_none"))
        return
    st.divider()
    strategy = FILE_TASKS[chosen][1]
    if chosen == "names":
        how = st.radio(
            t("names_how"),
            ["own", "date"],
            format_func=lambda value: t(f"names_{value}"),
            captions=[t("names_own_d"), t("names_date_d")],
            key=lk("names_how"),
        )
        if how == "own":
            render_rename_section(pipe)
            return
        strategy = OrganizationStrategy.RENAME_BY_DATE
    elif chosen == "more":
        what = st.radio(
            t("more_how"),
            [*(s.value for s in MORE_STRATEGIES), RATINGS_TASK],
            format_func=lambda value: t(
                "exif_header"
                if value == RATINGS_TASK
                else STRATEGY_KEYS[OrganizationStrategy(value)]
            ),
            captions=[
                *(t(f"{STRATEGY_KEYS[s]}_help") for s in MORE_STRATEGIES),
                t("exif_short"),
            ],
            key=lk("more_how"),
        )
        if what == RATINGS_TASK:
            render_ratings(pipe)
            return
        strategy = OrganizationStrategy(what)
    assert strategy is not None
    render_file_action(pipe, strategy)


def render_file_action(pipe: Pipeline, strategy: OrganizationStrategy) -> None:
    """What one way of sorting would do, with the photos, and the button that does it."""
    renaming = strategy in RENAMING
    mode = FileActionMode.MOVE
    if strategy not in (*MORE_STRATEGIES, *RENAMING):  # those were explained where chosen
        st.subheader(t(STRATEGY_KEYS[strategy]))
        st.markdown(t(f"{STRATEGY_KEYS[strategy]}_help"))
    if strategy is OrganizationStrategy.BY_PAGE and not pipe.state.pages:
        st.warning(t("no_album_pages"))
        return
    with st.expander(t("options"), icon=":material/tune:"):
        if not renaming:
            mode = st.radio(
                t("mode"),
                list(FileActionMode),
                format_func=lambda m: t(MODE_KEYS[m]),
                key=lk("organize_mode"),
                help=t("mode_help"),
            )
        options = organize_options(strategy)
    if options.max_per_folder is not None:
        skipped = pipe.skipped_by_limit(strategy, options)
        if skipped:
            st.caption(t("limit_note", n=skipped))

    planned = pipe.preview_organization(strategy, mode, options)
    if not planned:
        st.success(t("nothing_to_do"))
        return
    folders: dict[str, list[FileTransaction]] = {}
    for tx in planned:
        folders.setdefault(os.path.dirname(tx.destination), []).append(tx)
    count = f"{len(planned):,}"
    st.markdown(
        t("will_rename", n=count)
        if renaming
        else t(f"will_{mode.value}", n=count, folders=len(folders))
        + (" " + t("will_names") if options.rename_by_date else "")
    )
    if st.button(
        t("do_rename" if renaming else f"do_{mode.value}", n=count),
        type="primary",
        key="files_go",
    ):
        confirm(
            t(STRATEGY_KEYS[strategy]),
            t("confirm_rename" if renaming else f"confirm_{mode.value}", n=count),
            t("confirm_yes"),
            lambda: run_organization(strategy, mode, options),
        )
    st.caption(t("mode_safe"))
    st.markdown(f"**{t('will_look')}**")
    render_folder_previews(pipe, folders, renaming=renaming)


def render_folder_previews(
    pipe: Pipeline, folders: dict[str, list[FileTransaction]], *, renaming: bool
) -> None:
    """Each folder as it would look: its name, how many files, and the photos."""
    shown = st.session_state.get("folders_shown", FOLDERS_SHOWN)
    for folder, moves in list(sorted(folders.items()))[:shown]:
        photos = [
            photo for tx in moves if (photo := pipe.state.photos.get(tx.photo_id)) is not None
        ]
        name = relative(folder, pipe.root)
        with st.container(border=True):
            st.markdown(
                f"📁 **{t('folder_main') if name == '.' else ltr(html.escape(name))}** · "
                + t("folder_files", n=f"{len(moves):,}"),
                unsafe_allow_html=True,
            )
            visible = photos[:PHOTOS_PER_FOLDER]
            st.markdown(photo_row_html(visible, len(photos) - len(visible)), unsafe_allow_html=True)
            if renaming or Path(moves[0].source).name != Path(moves[0].destination).name:
                old, new = Path(moves[0].source).name, Path(moves[0].destination).name
                st.caption(
                    t("folder_names", old=ltr(html.escape(old)), new=ltr(html.escape(new))),
                    unsafe_allow_html=True,
                )
    if len(folders) > shown and st.button(t("folders_more", n=len(folders) - shown)):
        st.session_state["folders_shown"] = shown + FOLDERS_SHOWN * 3
        st.rerun()


def render_ratings(pipe: Pipeline) -> None:
    """Write the stars and tags into the files or next to them."""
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

    def write() -> None:
        start_job(
            t("exif_progress"),
            lambda job: pipe.write_metadata(job.progress, target),
            lambda report: st.session_state.update(metadata_report=report),
        )

    if st.button(t("exif_btn"), type="primary"):
        if target is MetadataTarget.XMP:
            write()
            st.rerun()
        confirm(t("exif_header"), t("confirm_exif", n=len(pipe.state.photos)), t("exif_btn"), write)
    report = st.session_state.get("metadata_report")
    if report is not None:
        cols = st.columns(4)
        cols[0].metric(t("exif_written"), report.written)
        cols[1].metric(t("exif_skipped"), report.skipped)
        cols[2].metric(t("exif_sidecars"), report.sidecars)
        cols[3].metric(t("exif_failed"), report.failed)
        if report.failures:
            with st.expander(t("files_failed", n=len(report.failures))):
                for rel_path, reason in report.failures.items():
                    st.markdown(f"- `{rel_path}` — {reason}")


# -------------------------------------------------------------- tab 3: album


def progress_steps(pipe: Pipeline) -> list[tuple[str, bool]]:
    """The guided steps with their done state, in the order a user takes them."""
    fit = pipe.album_fit()
    return [
        ("prog_scan", bool(pipe.state.photos)),
        ("prog_cull", bool(pipe.keepers())),
        ("prog_name", bool(pipe.album_title)),
        ("prog_plan", pipe.album_goal is not None),
        ("prog_fit", fit is not None and fit.status is FitStatus.FIT),
        ("prog_album", bool(pipe.state.pages)),
        (
            "prog_export",
            any(st.session_state.get(k) for k in ("pdf_path", "export_path", "portable_path")),
        ),
    ]


#: The tab where each step of the strip is done.
STEP_TABS = (
    "tab_cull",
    "tab_cull",
    "tab_album",
    "tab_album",
    "tab_album",
    "tab_album",
    "tab_studio",
)


def go_to(tab: str) -> None:
    """Open a tab (for button callbacks); ``tab`` is its text key."""
    st.session_state[lk("tabs")] = t(tab)


def render_progress(pipe: Pipeline) -> None:
    """A strip of steps, each a button to its tab, and what comes next."""
    steps = progress_steps(pipe)
    pending = next((index for index, (_, done) in enumerate(steps) if not done), None)
    with st.container(horizontal=True, key="ps_strip"):
        for index, (key, done) in enumerate(steps):
            tone = "done" if done else "now" if index == pending else "later"
            st.button(
                f"{'✓' if done else '○'} {t(key)}",
                key=f"ps_{tone}_{key}",
                on_click=go_to,
                args=(STEP_TABS[index],),
            )
    render_hint(pipe, steps)


def tab_help(name: str) -> None:
    """The explanation on top of a tab: what it is for and what to do in it."""
    st.markdown(
        help_html(
            {"cull": "cull", "organize": "open", "album": "build", "studio": "export"}[name],
            t(f"help_{name}_t"),
            t(f"help_{name}_s"),
            t(f"help_{name}_d"),
            [t(f"help_{name}_{number}") for number in (1, 2, 3)],
        ),
        unsafe_allow_html=True,
    )


def open_tab_key() -> str:
    """Text key of the tab the user is in."""
    here = st.session_state.get(lk("tabs"))
    return next((key for key in TAB_KEYS if t(key) == here), TAB_KEYS[0])


def hint(pipe: Pipeline, steps: list[tuple[str, bool]]) -> tuple[str, str, str]:
    """What to do now in the open tab: text key, and a button (text key, tab) or two blanks."""
    done = dict(steps)
    match open_tab_key():
        case "tab_cull":
            if not done["prog_cull"]:
                return "hint_cull_none", "", ""
            return "hint_cull", "hint_to_album", "tab_album"
        case "tab_organize":
            return "hint_organize", "hint_to_album", "tab_album"
        case "tab_album":
            if not done["prog_cull"]:
                return "hint_album_none", "hint_to_photos", "tab_cull"
            for step in ("name", "plan", "fit", "album"):
                if not done[f"prog_{step}"]:
                    return f"hint_{step}", "", ""
            return "hint_built", "hint_to_studio", "tab_studio"
        case "tab_studio":
            if not done["prog_album"]:
                return "hint_no_album", "hint_to_album", "tab_album"
            return "hint_done" if done["prog_export"] else "hint_export", "", ""
    return "hint_guide", "", ""


def render_hint(pipe: Pipeline, steps: list[tuple[str, bool]]) -> None:
    """One line about the open tab: what to do here, and where to go when finished."""
    text, button, tab = hint(pipe, steps)
    with st.container(horizontal=True, vertical_alignment="center", key="ps_next"):
        st.markdown(t(text))
        if button:
            st.button(t(button), key="ps_next_go", type="primary", on_click=go_to, args=(tab,))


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
            pages=pages_text(goal.pages),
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


def render_plan(pipe: Pipeline) -> None:
    """Album tab, part 1: name and size."""
    st.caption(t("plan_intro"))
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
        flash(t("plan_saved", pages=pages_text(saved.pages), per=saved.photos_per_page))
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
            pages=pages_text(goal.pages),
            per=goal.photos_per_page,
            needed=fit.target,
            kept=fit.selected,
        )
    )
    st.caption(t("plan_next_fit") if fit.status is not FitStatus.FIT else t("fit_fit"))


def render_fit(pipe: Pipeline) -> None:
    """Album tab, part 2: bring the number of kept photos to the plan, by days or by quality."""
    fit = pipe.album_fit()
    key = f"fit_{pipe.root}"
    if fit is None:
        st.info(t("fit_needs_plan"))
        render_days(pipe, key, GroupBy.DAY)
        return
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
    render_days(pipe, key, by, pipe.suggested_quotas(by))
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


DAY_PHOTOS = 12
DAYS_HEIGHT = 640


def on_pick(key: str) -> None:
    """Callback: a click on a photo in a row put it in or took it out."""
    choice = st.session_state[key].toggle
    if choice:
        on_toggle_selected(choice["id"], bool(choice["keep"]))


def on_show_day(key: str, everything: bool) -> None:
    """Callback: show all the photos of a day, or only the first ones that are in."""
    st.session_state[key] = everything


def render_days(
    pipe: Pipeline, key: str, by: GroupBy, suggested: dict[str, int] | None = None
) -> None:
    """The photos of the album, day by day; a click puts one in or takes it out.

    With ``suggested`` there is also a number for each day: how many to keep.
    """
    photos_by_unit = pipe.photos_by_unit(by) if open_tab_key() == "tab_album" else {}
    units = pipe.unit_overview(by)
    # A long list scrolls by itself, so the button that builds stays close.
    area = st.container(height=DAYS_HEIGHT if len(units) > 3 else "content", border=False)
    for info in units:
        photos = photos_by_unit.get(info.key, [])
        open_key = f"day_open_{by.value}_{info.key}"
        everything = st.session_state.get(open_key, False)
        kept = [photo for photo in photos if photo.is_selected]
        visible = photos if everything else kept[:DAY_PHOTOS]
        with area, st.container(border=True):
            title, number = st.columns([5, 1], vertical_alignment="center")
            name = (
                day_label(date.fromisoformat(info.key), lang())
                if by is GroupBy.DAY
                else event_label(info.title, lang())
            )
            title.markdown(f"**{name}** · {t('day_in', n=info.kept, total=info.available)}")
            if suggested is not None:
                number.number_input(
                    t("day_keep"),
                    0,
                    max(info.available, 0),
                    min(suggested.get(info.key, info.kept), info.available),
                    key=f"{key}_{by.value}_{info.key}",
                )
            if visible:
                pick_key = f"pick_{by.value}_{info.key}"
                pick_photos(
                    [
                        {
                            "id": photo.photo_id,
                            "name": photo.name,
                            "src": small_thumbnails().data_uri(photo),
                            "kept": photo.is_selected,
                        }
                        for photo in visible
                    ],
                    rtl=lang() == "he",
                    add=t("pick_add"),
                    drop=t("pick_drop"),
                    key=pick_key,
                    on_toggle=lambda pick_key=pick_key: on_pick(pick_key),
                )
            if everything or len(photos) > len(visible):
                st.button(
                    t("day_less") if everything else t("day_all", n=len(photos)),
                    key=f"{open_key}_btn",
                    on_click=on_show_day,
                    args=(open_key, not everything),
                )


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
    tab_help("album")
    keepers = pipe.keepers()
    if not keepers:
        st.info(t("no_keepers"))
        return

    st.subheader(t("plan_header"))
    render_plan(pipe)
    st.divider()
    st.subheader(t("fit_header"))
    render_fit(pipe)
    st.divider()
    st.subheader(t("build_header"))

    left, right = st.columns(2)
    fit, goal = pipe.album_fit(), pipe.album_goal
    page_count = goal.pages if goal and fit and fit.status is FitStatus.FIT else None
    max_per_page = 4
    if page_count:
        left.info(t("build_as_planned", pages=pages_text(page_count)))
    else:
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

    st.caption(t("autopilot_text", n=len(keepers)))
    if st.button(t("autopilot_btn"), type="primary"):

        def build() -> None:
            pages = pipe.generate_album(max_per_page, chapter_breaks, page_count)
            st.session_state["page_number"] = 1
            flash(t("album_built", n=pages_text(len(pages))))

        if pipe.state.pages:
            confirm(
                t("autopilot_btn"),
                t("confirm_rebuild", n=pages_text(len(pipe.state.pages))),
                t("rebuild_btn"),
                build,
            )
        else:
            build()
            st.rerun()

    total_pages = len(pipe.state.pages)
    if total_pages:
        unused = len(pipe.unused_keepers())
        st.success(
            t("album_status", n=pages_text(total_pages))
            + (t("album_unplaced", n=unused) if unused else t("album_all_placed"))
        )

        if open_tab_key() == "tab_album":
            render_pages_overview(pipe)

    with st.expander(t("wizard")):
        render_wizard(pipe, max_per_page, page_count)


PAGES_PER_ROW = 4
PAGES_SHOWN = 12


def on_open_page(number: int) -> None:
    """Callback: edit an album page in tab 4."""
    st.session_state["page_number"] = number
    go_to("tab_studio")


def render_pages_overview(pipe: Pipeline) -> None:
    """The pages that were built, with their photos."""
    st.markdown(f"**{t('pages_title')}**")
    pages = pipe.state.pages
    shown = st.session_state.get("pages_shown", PAGES_SHOWN)
    for start in range(0, min(len(pages), shown), PAGES_PER_ROW):
        row = pages[start : min(start + PAGES_PER_ROW, shown)]
        for offset, (column, page) in enumerate(zip(st.columns(PAGES_PER_ROW), row, strict=False)):
            number = start + offset + 1
            photos = [pipe.state.photos[pid] for pid in page.photo_ids if pid in pipe.state.photos]
            with column, st.container(border=True, height="stretch"):
                st.markdown(photo_row_html(photos, look="ps-page"), unsafe_allow_html=True)
                st.button(
                    t("page_edit", n=number),
                    key=f"page_edit_{page.page_id}",
                    on_click=on_open_page,
                    args=(number,),
                    width="stretch",
                )
    if len(pages) > shown and st.button(t("pages_more", n=len(pages) - shown)):
        st.session_state["pages_shown"] = shown + PAGES_SHOWN * 3
        st.rerun()


def render_wizard(pipe: Pipeline, max_per_page: int, page_count: int | None) -> None:
    """Build or rebuild the album one event at a time."""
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
        pages = pipe.generate_chapter(chosen, max_per_page, page_count)
        flash(t("chapter_flash", name=event_label(chosen, lang()), n=pages_text(len(pages))))
        st.rerun()
    if cols[2].button(t("build_next"), width="stretch", disabled=not pending):
        pages = pipe.generate_chapter(pending[0].cluster_id, max_per_page, page_count)
        flash(
            t("chapter_flash", name=event_label(pending[0].title, lang()), n=pages_text(len(pages)))
        )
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
        bleed_mm=BLEED_MM if st.session_state.get("export_bleed") else 0,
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
            case "auto_focus":
                pipe.reset_focal_point(photo_id)
            case "cover":
                pipe.set_cover_photo("" if pipe.state.cover_photo_id == photo_id else photo_id)
            case "caption":
                pipe.set_caption(photo_id, st.session_state[f"caption_{photo_id}"])
    except (ValueError, KeyError) as exc:
        flash(translate_error(exc), "error")


def on_arrange(page_id: str, key: str) -> None:
    """Callback: photos were dragged into a new order."""
    order = st.session_state[key].get("order")
    if order:
        try:
            pipeline().reorder_page(page_id, [str(pid) for pid in order])
        except (ValueError, KeyError) as exc:
            flash(translate_error(exc), "error")


def on_focus(key: str) -> None:
    """Callback: a point was clicked that must survive the crop."""
    focus = st.session_state[key].get("focus")
    if focus and focus.get("id") in pipeline().state.photos:
        pipeline().set_focal_point(focus["id"], float(focus["x"]), float(focus["y"]))


def on_step_page(offset: int) -> None:
    """Callback: go to the previous or next page."""
    st.session_state["page_number"] = st.session_state.get("page_number", 1) + offset


def render_page_photo(
    pipe: Pipeline, page: AlbumPage, slot: int, photo_id: str, other_pages: dict[str, str]
) -> None:
    """One photo of the open page: its caption, and a menu with everything else."""
    photo = pipe.state.photos[photo_id]
    row = st.columns([3, 5, 2], vertical_alignment="center")
    row[0].markdown(
        f"**{t('slot', n=slot + 1)}** · {ltr(html.escape(photo.name))}", unsafe_allow_html=True
    )
    caption_key = f"caption_{photo_id}"
    st.session_state[caption_key] = photo.caption
    row[1].text_input(
        t("caption_field"),
        key=caption_key,
        placeholder=t("caption_field"),
        label_visibility="collapsed",
        max_chars=200,
        on_change=on_page_action,
        args=("caption", page.page_id, photo_id),
    )
    with row[2].popover(t("photo_menu"), width="stretch"):
        st.button(
            t("earlier"),
            key=f"up_{photo_id}",
            on_click=on_page_action,
            args=("reorder", page.page_id, photo_id, -1),
            disabled=slot == 0,
            width="stretch",
        )
        st.button(
            t("later"),
            key=f"down_{photo_id}",
            on_click=on_page_action,
            args=("reorder", page.page_id, photo_id, 1),
            disabled=slot == len(page.photo_ids) - 1,
            width="stretch",
        )
        target_label = st.selectbox(
            t("move_to"),
            list(other_pages) or [t("no_free_page")],
            key=lk(f"target_{photo_id}"),
        )
        st.button(
            t("move"),
            key=f"move_{photo_id}",
            on_click=on_page_action,
            args=("move", other_pages.get(target_label, ""), photo_id),
            disabled=not other_pages,
            width="stretch",
        )
        st.button(
            t("cover_unset" if pipe.state.cover_photo_id == photo_id else "cover_set"),
            key=f"cover_{photo_id}",
            on_click=on_page_action,
            args=("cover", page.page_id, photo_id),
            width="stretch",
        )
        st.button(
            t("focus_auto"),
            key=f"focus_{photo_id}",
            on_click=on_page_action,
            args=("auto_focus", page.page_id, photo_id),
            disabled=not photo.focal_locked,
            width="stretch",
        )
        st.button(
            t("remove"),
            key=f"remove_{photo_id}",
            on_click=on_page_action,
            args=("remove", page.page_id, photo_id),
            width="stretch",
        )


def render_studio_tab(pipe: Pipeline) -> None:
    """Tab 4: page-by-page editor and print export."""
    tab_help("studio")
    pages = pipe.state.pages
    if not pages:
        st.info(t("studio_empty"))
        return

    render_undo_edit("studio")
    page_count = len(pages)
    number = min(max(st.session_state.get("page_number", 1), 1), page_count)
    st.session_state["page_number"] = number

    nav = st.columns([2, 2, 2, 5])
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
        document = pipe.render_page_preview(page.page_id, export_options(), thumbnails().data_uri)
        st.iframe(document, height=470)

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
    st.caption(t("arrange_help"))
    arrange_key = f"arrange_{page.page_id}"
    arrange_photos(
        [
            {
                "id": photo_id,
                "name": pipe.state.photos[photo_id].name,
                "src": thumbnails().data_uri(pipe.state.photos[photo_id]),
                "x": pipe.state.photos[photo_id].focal_x,
                "y": pipe.state.photos[photo_id].focal_y,
            }
            for photo_id in page.photo_ids
        ],
        rtl=lang() == "he",
        key=arrange_key,
        on_order=lambda: on_arrange(page.page_id, arrange_key),
        on_focus=lambda: on_focus(arrange_key),
    )
    for slot, photo_id in enumerate(page.photo_ids):
        render_page_photo(pipe, page, slot, photo_id, other_pages)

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


def export(key: str, make: Callable[[ExportOptions], Path]) -> None:
    """Make an album file outside the page; ``key`` remembers where it was saved."""
    settings = export_options()

    def failed(exc: Exception) -> None:
        if isinstance(exc, BrowserNotFoundError):
            flash(t("pdf_no_browser"), "error")
        else:
            flash(t("export_failed", error=translate_error(exc)), "error")

    start_job(
        t("rendering"),
        lambda job: make(settings),
        lambda path: st.session_state.update({key: str(path)}),
        on_error=failed,
    )
    st.rerun()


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
    toggles[0].checkbox(t("cover"), value=True, key="export_cover", help=t("cover_help"))
    toggles[1].checkbox(t("crop"), value=True, key="export_crop", help=t("crop_help"))
    toggles[2].checkbox(t("bleed"), value=False, key="export_bleed", help=t("bleed_help"))
    extras = st.columns(3)
    extras[0].selectbox(t("print_dpi"), [300, 150], key="export_dpi", help=t("print_dpi_help"))
    extras[1].checkbox(t("captions"), value=False, key="export_captions")
    extras[2].checkbox(t("badges"), value=False, key="export_badges", help=t("badges_help"))

    spread_cols = st.columns(4)
    spreads = spread_cols[0].checkbox(
        t("spreads"), value=False, key="export_spreads", help=t("spreads_help")
    )
    spread_cols[1].checkbox(
        t("lone_first"), value=True, key="export_lone_first", disabled=not spreads
    )
    spread_cols[2].checkbox(
        t("lone_last"), value=False, key="export_lone_last", disabled=not spreads
    )

    spread_cols[3].checkbox(t("embed"), value=True, key="export_embed", help=t("embed_help"))

    render_print_quality(pipe)
    missing = pipe.missing_album_files()
    if missing:
        st.warning(t("missing_files", n=len(missing)))
        with st.expander(t("missing_list")):
            for name in missing:
                st.text(name)

    buttons = st.columns(3)
    if buttons[0].button(
        t("export_pdf_btn"), type="primary", width="stretch", help=t("export_pdf_help")
    ):
        stem = Path(st.session_state["export_filename"].strip() or DEFAULT_ALBUM_FILENAME).stem
        export("pdf_path", lambda settings: pipe.export_pdf(settings, pipe.root / f"{stem}.pdf"))
    if buttons[2].button(t("export_btn"), width="stretch", help=t("export_html_help")):
        name = Path(st.session_state["export_filename"].strip() or DEFAULT_ALBUM_FILENAME).name
        if not name.lower().endswith((".html", ".htm")):
            name += ".html"
        export("export_path", lambda settings: pipe.export_album(settings, pipe.root / name))
    if buttons[1].button(t("export_portable_btn"), width="stretch", help=t("export_portable_help")):
        export("portable_path", lambda settings: pipe.export_portable(settings).parent)
    if st.session_state.get("pdf_path"):
        st.success(t("pdf_saved", path=st.session_state["pdf_path"]))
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
    """Open the Google Photos window (it takes the place of the tour)."""
    st.session_state["tour_open"] = False
    st.dialog(t("gphotos_title"), width="large")(render_gphotos_wizard)()


def render_gphotos_button(where: str) -> None:
    """A button that opens the Google Photos window (``where`` keeps widget keys unique)."""
    if st.button(t("gphotos_btn"), key=f"gphotos_{where}_{lang()}"):
        open_gphotos_wizard()


def guide_steps(pipe: Pipeline | None) -> list[GuideStep]:
    """The six steps to an album, with the open folder's own numbers."""
    tabs = ("tab_cull", "tab_cull", "tab_album", "tab_album", "tab_album", "tab_studio")
    if pipe is None:
        return [GuideStep(name, tab) for name, tab in zip(STEP_NAMES, tabs, strict=True)]
    done = dict(progress_steps(pipe))
    total, kept, goal = len(pipe.state.photos), len(pipe.keepers()), pipe.album_goal
    facts = {
        "open": t("fact_open", n=total),
        "cull": t("fact_cull", kept=kept, out=total - kept),
        "plan": t("fact_plan", pages=pages_text(goal.pages), per=goal.photos_per_page)
        if goal
        else "",
        "fit": t("fact_fit", kept=kept, target=goal.target_photos) if goal else "",
        "build": t("fact_build", pages=pages_text(len(pipe.state.pages)))
        if pipe.state.pages
        else "",
    }
    finished = {
        "open": done["prog_scan"],
        "cull": done["prog_cull"],
        "plan": done["prog_name"] and done["prog_plan"],
        "fit": done["prog_fit"],
        "build": done["prog_album"],
        "export": done["prog_export"],
    }
    return [
        GuideStep(name, tab, finished[name], facts.get(name, ""))
        for name, tab in zip(STEP_NAMES, tabs, strict=True)
    ]


GUIDE_COLUMNS = 3


def render_guide(pipe: Pipeline | None) -> None:
    """The guide: step cards that know where the user stands, and questions to open."""
    title, tour = st.columns([4, 1], vertical_alignment="center")
    title.subheader(t("guide_steps_title"))
    if tour.button(t("tour_btn"), key="tour_open_btn", width="stretch"):
        st.session_state["tour_index"] = 0
        st.session_state["tour_open"] = True

    steps = guide_steps(pipe)
    states = step_states(steps)
    for start in range(0, len(steps), GUIDE_COLUMNS):
        columns = st.columns(GUIDE_COLUMNS)
        for offset, column in enumerate(columns):
            index = start + offset
            step = steps[index]
            state = states[index] if pipe else StepState.LATER
            with column, st.container(border=True, key=f"ps_card_{state}_{step.name}"):
                st.markdown(
                    card_html(
                        index + 1,
                        step.name,
                        t(f"guide_{step.name}_t"),
                        t(f"guide_{step.name}_d"),
                        "" if state is StepState.LATER else t(f"state_{state}"),
                        step.fact,
                    ),
                    unsafe_allow_html=True,
                )
                if pipe is not None:
                    st.button(
                        t("take_me"),
                        key=f"guide_go_{step.name}",
                        type="primary" if state is StepState.NOW else "secondary",
                        on_click=go_to,
                        args=(step.tab,),
                        width="stretch",
                    )
    st.caption(t("guide_saved"))

    st.subheader(t("guide_questions"))
    search = st.text_input(
        t("guide_search"),
        key=lk("guide_search"),
        placeholder=t("guide_search_hint"),
        label_visibility="collapsed",
    )
    found = questions(t("guide"), search)
    if not found:
        st.info(t("guide_none"))
    for heading, body in found:
        with st.expander(heading, expanded=bool(search.strip()) and len(found) <= 2):
            st.markdown(body)


def close_tour() -> None:
    """The tour was finished, skipped or closed."""
    st.session_state["tour_open"] = False
    remember_tour()


def render_tour() -> None:
    """The opening tour: a few slides with back, next and skip."""
    last = len(TOUR_SLIDES) - 1
    index = min(st.session_state.get("tour_index", 0), last)
    name = TOUR_SLIDES[index]
    st.markdown(
        slide_html(name, t(f"tour_{name}_t"), t(f"tour_{name}_d"), index, len(TOUR_SLIDES)),
        unsafe_allow_html=True,
    )

    def move(to: int) -> None:
        st.session_state["tour_index"] = to

    back, skip, onward = st.columns(3)
    back.button(
        t("tour_back"),
        key="tour_back",
        disabled=index == 0,
        on_click=move,
        args=(index - 1,),
        width="stretch",
    )
    if index < last and skip.button(t("tour_skip"), key="tour_skip", width="stretch"):
        close_tour()
        st.rerun()
    if index < last:
        onward.button(
            t("tour_next"),
            key="tour_next",
            type="primary",
            on_click=move,
            args=(index + 1,),
            width="stretch",
        )
    elif onward.button(t("tour_done"), key="tour_done", type="primary", width="stretch"):
        close_tour()
        st.rerun()


def show_tour() -> None:
    """Open the tour when it was asked for, or by itself the very first time."""
    if "tour_open" not in st.session_state:
        st.session_state["tour_open"] = pipeline() is None and not tour_seen()
    if st.session_state["tour_open"]:
        st.dialog(t("tour_title"), on_dismiss=close_tour)(render_tour)()


def render_welcome() -> None:
    """Landing view shown before a folder is opened."""
    st.markdown(hero_html(t("tagline")), unsafe_allow_html=True)
    intro(t("welcome"))
    render_gphotos_button("welcome")
    render_guide(None)


TAB_KEYS = ("tab_cull", "tab_organize", "tab_album", "tab_studio", "tab_guide")


def main() -> None:
    """Application entry point."""
    st.set_page_config(page_title="PhotoSeder", page_icon=str(LOGO_PATH), layout="wide")
    restore_page()
    # The switch is not on the screen while a job runs, so its value is kept apart.
    st.session_state.setdefault("lang", st.session_state.get("lang_kept", DEFAULT_LANGUAGE))
    st.session_state["lang_kept"] = st.session_state["lang"]
    st.markdown(BASE_CSS, unsafe_allow_html=True)
    inject_direction()
    finished = finish_job()
    remember_page()
    if not finished:
        return
    render_sidebar()

    pipe = pipeline()
    if pipe is None:
        render_welcome()
        show_tour()
        return

    st.markdown(hero_html(t("tagline"), str(pipe.root)), unsafe_allow_html=True)
    show_flashes()
    if pipe.save_error:
        st.error(t("save_failed", error=pipe.save_error))

    if not pipe.state.photos:
        st.warning(t("no_photos"))
        if pipe.state.unreadable:
            st.write(pipe.state.unreadable)
        return

    labels = {t(key): key for key in TAB_KEYS}
    # The key changes with the language, so the open tab is carried over by hand.
    if lk("tabs") not in st.session_state:
        st.session_state[lk("tabs")] = t(st.session_state.get("open_tab", TAB_KEYS[0]))
    render_unfinished(pipe)
    render_progress(pipe)
    cull, organize, album, studio, guide = st.tabs(list(labels), key=lk("tabs"), on_change="rerun")
    st.session_state["open_tab"] = labels.get(st.session_state[lk("tabs")], TAB_KEYS[0])
    with cull:
        render_goal_banner(pipe)
        render_cull_tab(pipe)
    if organize.open:
        with organize:
            render_organize_tab(pipe)
    with album:
        render_album_tab(pipe)
    with studio:
        render_studio_tab(pipe)
    with guide:
        render_guide(pipe)
    show_tour()


main()
