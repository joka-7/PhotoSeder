"""User-interface texts in Hebrew and English.

Each language is a complete, separate set of strings: the screen never mixes
the two. Both dictionaries must contain exactly the same keys (a test checks
it). Texts may contain ``str.format`` placeholders such as ``{count}``.

Folder names created on disk (``_Rejected_Quality``, ``Best_Of`` ...) and the
EXIF keywords are deliberately the same in both languages, so that a library
organized in one language still works when the app is opened in the other.
"""

from __future__ import annotations

LANGUAGES: dict[str, str] = {"he": "עברית", "en": "English"}
DEFAULT_LANGUAGE = "he"

EN: dict[str, str] = {
    # ------------------------------------------------------------- general
    "language": "Language",
    "tagline": "Local-first photo culling and organizing. Nothing leaves this computer.",
    "welcome": (
        "Pick the good photos, drop the blurry and repeated ones, sort them into folders and "
        "build an album. **Everything stays on this computer.**\n\n"
        "**To begin:** press **Choose a folder…** in the sidebar."
    ),
    "no_photos": "No photos were found in this folder.",
    # ------------------------------------------------------------- sidebar
    "photo_folder": "Photo folder",
    "photo_folder_help": (
        "Paste the full path of the folder. Subfolders are included, and names in any "
        "language work. On Windows, hold Shift and right-click the folder, then choose "
        "'Copy as path'."
    ),
    "photo_folder_placeholder": r"e.g. C:\Photos\Trip or /home/me/Pictures/Trip",
    "browse": "Choose a folder…",
    "browse_title": "Choose the folder with your photos",
    "browse_failed": "No folder was chosen (or the folder window could not open). You can also paste the path below.",
    "open_scan": "Open & scan",
    "settings_now": "Right now: {kept} of {total} photos are kept.",
    "settings_last": "Your last change rejected {out} and restored {back}.",
    "rescan": "Check for changes",
    "rescan_help": "Reads only new or changed photos and re-applies your settings. Fast.",
    "rescan_scratch": "Scan again from scratch",
    "rescan_scratch_help": "Reads every photo again, ignoring what was saved. Slow on big folders. Your manual choices are kept.",
    "scan_scratch": "Every photo ({n}) was read again from scratch.",
    "scan_changes": "{new} new or changed photos were read. {same} were unchanged.",
    "scan_nochange": "Nothing changed in the folder. All {n} photos were checked again with your settings.",
    "enter_folder": "Enter the path of a folder that contains photos.",
    "cannot_open": "Cannot open folder: {error}",
    "scan_done": "Scan complete: {parts}.",
    "scan_moved": "{n} re-linked",
    "scan_removed": "{n} no longer on disk",
    "unreadable_flash": "{n} file(s) could not be read (see tab 1).",
    "unreadable_title": "{n} file(s) could not be read",
    "settings_title": "Settings",
    "settings_intro": (
        "These control what counts as a bad or repeated photo. Changes work at once; "
        "nothing is re-read from disk."
    ),
    "quality_section": "Quality",
    "blur": "Blur sensitivity",
    "blur_help": (
        "How sharp a photo must be. Higher = stricter: more photos are rejected as blurry. "
        "If good photos get rejected, lower it; if blurry ones slip through, raise it. "
        "Cameras differ, so try a few values."
    ),
    "reject_score": "Reject below overall score",
    "reject_score_help": (
        "Every photo gets a score from 0 to 1 (sharpness, exposure, size, open eyes). "
        "Photos under this number are rejected. Default 0.40."
    ),
    "exposure_gate": "Reject below exposure score",
    "exposure_gate_help": (
        "Rejects photos that are far too dark or too bright, even if they are sharp. Default 0.40."
    ),
    "hero": "Full page from score",
    "hero_help": (
        "In the album, a landscape or portrait with at least this score gets a page to itself."
    ),
    "hero_print": "Full page needs print score of at least",
    "hero_print_help": (
        "A photo with too few pixels would look soft on a full page. It must reach this "
        "print score (0 = tiny, 1 = sharp at A3) to get a page of its own. See the Guide."
    ),
    "similar_section": "Repeated and similar photos",
    "window": "Burst window (seconds)",
    "window_help": (
        "Photos taken within this many seconds of each other can count as the same shot. "
        "The best one is kept and the others are set aside."
    ),
    "hamming": "How alike photos must be (0-16)",
    "hamming_help": (
        "How different two photos may look and still count as repeats. 0 = practically "
        "identical, 16 = quite different. Default 6. Raise it to catch more repeats, "
        "lower it if different photos get rejected."
    ),
    "similar_anywhere": "Find look-alikes even when taken far apart",
    "similar_anywhere_help": (
        "Off: only photos taken close in time are compared. On: all photos are compared "
        "with each other, so a repeat taken days later or saved twice is found too. "
        "A bit slower on huge folders, and it can occasionally group two different photos "
        "of the same scene."
    ),
    "gap": "New event after a gap of (hours)",
    "gap_help": (
        "A pause this long between two photos starts a new event. Events are used for the "
        "folders and for the album chapters."
    ),
    "scan_reread": (
        "The saved measurements came from an older version or another face detector, "
        "so every image was read again."
    ),
    "detector_YuNet": "Face detector: YuNet (accurate).",
    "detector_Haar": (
        "Face detector: Haar (basic). For better eye detection run "
        "`python -m photoseder.services.face_models` once."
    ),
    "detector_none": (
        "No face detector is available, so the eye check is off. Run "
        "`python -m photoseder.services.face_models` once to enable it."
    ),
    "settings_foot": "Changes apply instantly: scores are recalculated from saved measurements.",
    # ------------------------------------------------------------ tab names
    "tab_cull": "1 · Choose photos",
    "tab_organize": "2 · Tidy files (optional)",
    "tab_album": "3 · The album",
    "tab_studio": "4 · Edit and save",
    "tab_guide": "Guide",
    # --------------------------------------------------------------- tab 1
    "total": "Total photos",
    "total_help": "Every photo found in the folder.",
    "keepers": "Kept",
    "keepers_help": "Photos that passed all checks (or that you restored).",
    "rej_quality": "Rejected: blur / exposure",
    "rej_quality_help": "Too blurry, too dark or too bright, or a low overall score.",
    "rej_dups": "Rejected: repeats",
    "rej_dups_help": (
        "A very similar photo was kept instead, because it scored better. "
        "This is the removal of repeated shots."
    ),
    "rej_manual": "Rejected by you",
    "rej_manual_help": "Photos you rejected by hand, and photos dropped to reach the album size.",
    "stars5": "5-star photos",
    "stars5_help": "The very best: score 0.85 and above.",
    "avg_score": "Average score",
    "avg_score_help": "The mean overall score (0-1) of the kept photos.",
    "stats_shape": "Shape of the kept photos",
    "stats_scene": "Type of the kept photos",
    "stats_stars": "Stars of the kept photos",
    "stats_print": "Largest print size of the kept photos",
    "stats_print_help": (
        "How many kept photos can be printed sharply up to each standard size. "
        "'-' means too small even for 10x15."
    ),
    "shape_horizontal": "Wide",
    "shape_vertical": "Tall",
    "shape_square": "Square",
    "shape_help": "Wide = wider than tall. Tall = taller than wide. This is the frame, not the subject.",
    "scene_landscape": "Scenery",
    "scene_portrait": "Portrait",
    "scene_group": "Group",
    "scene_general": "General",
    "scene_help": (
        "Scenery = a sharp wide photo with no faces. Portrait = one or two faces that fill "
        "a good part of the frame. Group = three or more faces, or small faces. "
        "General = everything else. You can change it on each photo."
    ),
    "filters": "Filters",
    "f_show": "Show",
    "f_all": "All photos",
    "f_keepers": "Kept",
    "f_heroes": "5-star photos",
    "f_quality": "Rejected: blurry / exposure",
    "f_dups": "Rejected: repeats",
    "f_manual": "Rejected by you",
    "f_scene": "Type",
    "f_all_scenes": "All types",
    "f_shape": "Shape",
    "f_all_shapes": "All shapes",
    "f_stars": "At least stars",
    "f_event": "Event",
    "f_all_events": "All events",
    "f_print": "Printable at least",
    "f_print_any": "Any size",
    "f_sort": "Sort by",
    "sort_time": "Time taken",
    "sort_best": "Score: best first",
    "sort_worst": "Score: worst first",
    "sort_size": "Print size: largest first",
    "no_match": "No photos match these filters.",
    "page_of": "Page {cur} of {n}",
    "per_page": "Photos per page",
    "per_page_help": "How many photos the gallery shows on each page. Type a number or use the arrows.",
    "gal_first": "First",
    "gal_prev": "Previous",
    "gal_next": "Next",
    "gal_last": "Last",
    "showing": "Showing {a}-{b} of {c} photos.",
    "preview_missing": "Preview unavailable",
    "score": "score {value}",
    "kept": "Kept",
    "kept_restored": "Kept (restored by you)",
    "rejected": "Rejected",
    "reject_btn": "Reject",
    "restore_btn": "Restore",
    "scene_field": "Type",
    "stars_field": "Stars",
    "details": "Details",
    "detail_size": "{w} x {h} px ({mp} megapixels), {shape}",
    "detail_sharp": "Sharpness **{v}** (raw value {raw})",
    "detail_expo": "Exposure **{v}** (too dark {low}, too bright {high})",
    "detail_res": "Size score **{v}**",
    "detail_faces": "Faces **{n}** ({area} of the frame), open eyes **{eyes}**",
    "detail_event": "Event: {event}",
    "detail_burst": "Part of a group of similar photos (burst)",
    "detail_print": "Prints sharply up to **{size}**; print score **{score}**",
    "detail_print_none": "Too small to print sharply even at 10x15; print score **{score}**",
    "reset_auto": "Back to automatic",
    "reason_expo_over": "Overexposed (exposure {v})",
    "reason_expo_under": "Underexposed (exposure {v})",
    "reason_expo_low": "Low contrast (exposure {v})",
    "reason_blur": "Blurry (sharpness {v})",
    "reason_low": "Low overall quality (score {v})",
    "reason_dup": "Repeat: a better, similar photo was kept",
    "reason_dup_chosen": "Repeat: you chose a similar photo instead",
    "reason_manual": "Rejected by you",
    "reason_fitted": "Not needed for the album size",
    "build_as_planned": "The album will have {pages}, as planned.",
    "prob_blurry": "Blurry",
    "prob_overexposed": "Too bright",
    "prob_underexposed": "Too dark",
    "prob_low_contrast": "Flat, low contrast",
    "prob_closed_eyes": "Eyes may be closed",
    "prob_repeat": "Repeat",
    "prob_low_res": "Too small to print",
    # --------------------------------------------------------------- tab 2
    "org_header": "What to do with the files?",
    "strategy": "What to do",
    "mode": "What to do with the original file",
    "nav_title": "Work folder by folder",
    "nav_text": "After sorting the photos into day folders, open one folder at a time and go through the steps for it.",
    "nav_at_home": "You are in the main folder. It has {n} sub-folders with photos.",
    "nav_at": "Folder {i} of {n}: {name} ({count} photos)",
    "nav_prev": "Previous",
    "nav_next": "Next",
    "nav_jump": "Go to folder",
    "nav_main": "Main folder ({name})",
    "eyes_section": "Eyes",
    "eyes_min": "Check eyes only on faces covering at least (% of the photo)",
    "eyes_min_help": (
        "Eye detection is rough, and it sometimes finds 'faces' that are not faces, for example in scenery. "
        "Faces smaller than this share of the photo are ignored: they get no label and do not lower the score. "
        "0 switches the eye check off completely. Default 4."
    ),
    "eyes_strict": "Strict: also flag when only one eye is found",
    "eyes_strict_help": (
        "Off: a face is flagged only when no eye is found at all, which allows slightly closed eyes. "
        "On: one visible eye is not enough."
    ),
    "st_day": "Folders by day",
    "st_day_help": (
        "Every photo, also a rejected one, goes into a folder named after the day it was "
        "taken, such as `2026-10-15`."
    ),
    "st_cull": "Setting the rejected photos aside",
    "st_cull_help": (
        "Moves rejected photos into `_Rejected_Quality` (blurry, dark, bright) and "
        "`_Rejected_Duplicates` (repeats). The kept photos stay where they are."
    ),
    "st_event": "Sort into folders by event / date",
    "st_event_help": (
        "One folder per event, named like `2026-10-15_Morning`. Only kept photos are moved."
    ),
    "st_page": "Sort into folders by album page",
    "st_page_help": (
        "One folder per album page, `Album_Pages/Page_01`, `Page_02` and so on, holding the photos "
        "of that page. Build the album first (tab 3). Handy for sending a page at a time to a "
        "designer or a print shop."
    ),
    "page_numbering": "Number the files in page order",
    "page_numbering_help": "Adds 01_, 02_ ... in front of each name so the folder lists the photos as on the page.",
    "no_album_pages": "The album has no pages yet. Build it in tab 3 first.",
    "st_scene": "Sort into folders by type",
    "st_scene_help": (
        "Folders `Landscapes`, `Portraits`, `Groups` and `General`. Only kept photos are moved."
    ),
    "st_best": "Collect the best photos",
    "st_best_help": "Puts the kept photos rated 4 or 5 stars in a folder called `Best_Of`.",
    "st_rename": "Rename files by date and time",
    "st_rename_help": (
        "Renames every file in place to its capture time, like `2026-10-15_09-30-12.jpg`, "
        "so the files sort and filter by date. Works on all photos, kept or not."
    ),
    "mode_move": "Move — the files leave their current folder",
    "mode_copy": "Copy — originals stay (uses more disk space)",
    "mode_link": "Hard link — originals stay, no extra space (same disk only)",
    "mode_help": (
        "Move is the usual choice. Copy is the safest for a first try. A hard link looks "
        "like a second copy but takes no extra space. Renaming always renames in place."
    ),
    "mode_safe": "Existing files are never overwritten; a clash gets a `_1` ending.",
    "options": "Options (you can leave them alone)",
    "limit_on": "Limit the number of photos per folder",
    "limit_on_help": (
        "Stops a folder from getting too many photos. Only the best-scoring photos go in; "
        "the others stay where they are. Does not apply to the rejected folders."
    ),
    "limit_n": "Most photos per folder",
    "limit_n_help": "For example 30: each event folder gets at most its 30 best photos.",
    "limit_note": "{n} photo(s) would stay out because of the limit.",
    "rename_on": "Also rename the files by date and time",
    "rename_on_help": (
        "Gives each moved or copied file a name like `2026-10-15_09-30-12.jpg`. "
        "If two photos share the same second, the second gets `_1`."
    ),
    "companions_on": "Include videos, RAW files and .xmp sidecars",
    "companions_help": (
        "Files with the same name as a photo (like `IMG_0001.dng` or `IMG_0001.mov` next to "
        "`IMG_0001.jpg`) go to the same folder as the photo, and are renamed with it. When "
        "sorting by day or event, other videos and RAW files are filed by their date. "
        "Undo brings them back too."
    ),
    "compare_btn": "Compare with the kept photo",
    "compare_title": "Which one to keep?",
    "compare_help": (
        "These are shots from the same burst. The one on the left is kept now. "
        "Pick the one you prefer."
    ),
    "compare_kept": "Kept now",
    "compare_other": "Rejected",
    "compare_sharp": "Sharpness {value}",
    "compare_eyes": "Eyes open {value}",
    "compare_swap": "Keep the right one instead",
    "compare_close": "Leave as is",
    "compare_swapped": "Swapped. Your choice is kept even if you change the settings.",
    "compare_gone": "This photo is not part of a burst with a kept photo any more.",
    "rename_keep": "Keep the old name at the end",
    "rename_keep_help": "Makes `2026-10-15_09-30-12_IMG_1234.jpg` instead.",
    "undo_btn": "Take back the last action",
    "nothing_to_do": "Nothing to move here: the files this option is about are already in place.",
    "undone_flash": "Undone: {name} ({n} file(s) restored{extra}).",
    "undone_stuck": ", {n} could not be restored",
    "exif_header": "Write ratings and tags into the files (EXIF)",
    "exif_text": (
        "Writes the star rating, and the keywords type, quality level and event, inside each "
        "JPEG, so Windows Explorer and many viewers can search and sort by them. Only the "
        "information block is changed; the picture itself is not touched. Other formats "
        "are skipped."
    ),
    "exif_btn": "Write ratings and tags",
    "exif_progress": "Writing...",
    "exif_written": "Written",
    "exif_skipped": "Skipped (not JPEG)",
    "exif_failed": "Failed",
    "exif_sidecars": "Sidecar files",
    "target_label": "Where to write",
    "target_exif": "Inside the JPEG files",
    "target_xmp": "Sidecar .xmp files",
    "target_both": "Both",
    "target_help": (
        "Inside the JPEG files rewrites each file (JPEG only). Sidecar .xmp files are small "
        "files saved next to the photos: they work for every format (HEIC, PNG, RAW), leave the "
        "photos untouched and are read by Lightroom, Bridge and digiKam."
    ),
    # --------------------------------------------------------------- tab 3
    "no_keepers": "There are no kept photos yet. Scan a folder and review it in tab 1.",
    "max_page": "Most photos per page",
    "max_page_help": "Between 1 and 12. Pages with 4 or more photos use only snapshots of people or everyday scenes; other photos stay at 3. Fewer photos per page means bigger photos.",
    "chapter_breaks": "Start every event on a new page",
    "chapter_breaks_help": "Gives each event its own heading and begins it on a fresh page.",
    "autopilot_text": (
        "Lays out all {n} kept photos in one go. "
        "Photos are placed by quality, size and shape: only high-scoring photos that can "
        "be printed large get a full page, and the best one leads each group of three."
    ),
    "autopilot_btn": "Build the whole album",
    "album_built": "Album built: {n}. Edit and export it in tab 4.",
    "wizard": "Build one event at a time",
    "wizard_text": "Build or rebuild a single event; the others are left alone.",
    "col_chapter": "Event (a day part)",
    "col_from": "Started",
    "col_to": "Ended at",
    "col_keepers": "Photos kept",
    "col_pages": "Album pages",
    "col_status": "Built yet?",
    "built": "Built",
    "not_built": "Not built",
    "build_this": "Build this event",
    "build_next": "Build next unbuilt",
    "clear_album": "Clear album",
    "chapter_flash": "Event {name}: {n}.",
    "album_cleared": "Album cleared.",
    "album_status": "The album has {n}",
    "album_all_placed": "; every kept photo is placed.",
    "album_unplaced": "; {n} kept photo(s) are not placed yet.",
    # --------------------------------------------------------------- tab 4
    "studio_empty": "The album is empty. Build it in tab 3 first.",
    "prev": "Previous",
    "next": "Next",
    "page": "Page",
    "page_x_of": "**Page {n} of {total}** · {template}",
    "chapter_tag": " · event {name}",
    "layout": "Page layout",
    "layout_help": "Layouts that can hold the photos on this page.",
    "auto_layout": "Automatic layout",
    "page_earlier": "Page earlier",
    "page_later": "Page later",
    "delete_page": "Delete page",
    "delete_page_help": "The photos go back to the unplaced pool.",
    "photos_on_page": "Photos on this page",
    "page_n": "Page {n}",
    "slot": "Place {n}",
    "earlier": "Earlier",
    "later": "Later",
    "move_to": "Move to",
    "no_free_page": "No page with room",
    "move": "Move",
    "remove": "Remove",
    "unused": "Photos not in the album ({n})",
    "pool_photo": "Photo",
    "add_here": "Add to this page",
    "new_page_after": "New page after this one",
    "all_placed": "Every kept photo is in the album.",
    "export_header": "Export for printing",
    "album_title": "Album title",
    "default_title": "My album",
    "page_format": "Page format",
    "file_name": "File name",
    "embed": "Put the photos inside the file",
    "embed_help": "On: one self-contained file. Off: the file links to your photos and breaks if they move.",
    "crop": "Crop photos to fill their frame",
    "crop_help": "Off: whole photos are shown with white space around them.",
    "cover": "Add a cover page",
    "rename_mode": "What to rename",
    "rename_mode_one": "One photo",
    "rename_mode_many": "Many photos",
    "rename_pick": "Photo",
    "rename_new": "New name (without .jpg)",
    "rename_prefix": "Name for all (for example Paris)",
    "rename_start": "First number",
    "rename_only_kept": "Only the photos I kept",
    "rename_need_prefix": "Type a name, for example Paris, and you will get Paris_001, Paris_002...",
    "rename_same": "Nothing to change: the names are already like this.",
    "rename_will": "{n} files will be renamed:",
    "rename_col_old": "Name now",
    "rename_col_new": "New name",
    "rename_more": "And {n} more.",
    "rename_btn": "Rename",
    "spreads": "Show two pages together",
    "spreads_help": "Like an open book: two pages side by side on the screen. Printing is not affected.",
    "lone_first": "First page alone",
    "lone_last": "Last page alone",
    "fit_unit": "Choose by",
    "fit_unit_day": "Whole days",
    "fit_unit_event": "Parts of a day",
    "export_btn": "Single file (HTML)",
    "rendering": "Building the album...",
    "export_failed": "Export failed: {error}",
    "export_saved": "The album was saved to `{path}` ({mb} MB).",
    "export_tip": (
        "Open the file in your browser and print it (Ctrl/Cmd + P), then choose Save as PDF. "
        "Set margins to None and turn on Background graphics."
    ),
    "download_copy": "Download a copy",
    "print_dpi": "Print resolution (dpi)",
    "print_dpi_help": "300 for sharp prints, 150 for a smaller folder.",
    "captions": "Date and name on photos without a caption",
    "badges": "Quality badges",
    "badges_help": "Mark photos whose resolution is too low to print well.",
    "quality_excellent": "Excellent (300+ dpi)",
    "quality_good": "Good (150-300 dpi)",
    "quality_low": "Low (under 150 dpi)",
    "quality_low_list": "{n} photos may print soft",
    "quality_row": "Page {page}: {name} - {dpi} dpi",
    "export_portable_btn": "Folder with album and photos",
    "export_portable_help": "A folder with album.html and an images folder; copy it anywhere.",
    "portable_saved": "The portable album folder was saved to `{path}`.",
    "err_only_keepers": "Only kept photos can be placed in the album.",
    "err_page_full": "A page holds at most {n} photos.",
    "err_template_small": "That layout holds fewer photos than the page has.",
    "err_no_pages": "The album has no pages yet; build it first.",
    # ------------------------------------------------------ enum labels
    "tpl_hero_single": "One big photo",
    "tpl_duo_vertical": "Two side by side",
    "tpl_duo_horizontal": "Two stacked",
    "tpl_trio_feature": "Three, one large",
    "tpl_quad_grid": "Four in a grid",
    "tpl_five_feature": "Five, one large",
    "tpl_six_grid": "Six in a grid",
    "tpl_grid_8": "Eight in a grid",
    "tpl_grid_9": "Nine in a grid",
    "tpl_grid_10": "Ten in a grid",
    "tpl_grid_12": "Twelve in a grid",
    "size_a4_landscape": "A4 landscape (297 x 210 mm)",
    "size_square": "Square (210 x 210 mm)",
    # --------------------------------------------------------------- guide
    # ---------------------------------------------------------------- plan
    "plan_header": "1 · Name and size",
    "fit_header": "2 · The photos that go in",
    "build_header": "3 · Build the pages",
    "plan_summary": "{pages} x {per} photos = {needed} photos needed. Kept so far: {kept}.",
    "plan_next_fit": "Now decide which photos go in, right below.",
    "fit_needs_plan": (
        "These are the photos you kept. Set the size of the album above, and we will say how "
        "many of them fit."
    ),
    "fit_mode": "How do you want to choose?",
    "fit_mode_days": "By days",
    "fit_mode_quality": "By photo quality",
    "fit_days_help": (
        "These are the photos in the album now, day by day. A click takes a photo out. Next to "
        "each day you can type how many to keep, and the best of that day are chosen."
    ),
    "day_keep": "Keep",
    "day_total": "You chose {total} photos. The album needs {target}.",
    "day_apply": "Pick by these numbers",
    "fit_nothing": "Nothing to suggest: the number of photos already fits the plan.",
    "pin_btn": "Pin",
    "pin_help": "Keep this photo by hand: it is never dropped automatically, even when the album is trimmed to size.",
    "plan_intro": "Name the album, then choose its pages and photos per page.",
    "plan_name": "Album name",
    "plan_name_help": "Shown on the cover and used in the file names.",
    "plan_pages": "Number of pages",
    "plan_pages_other": "Other number...",
    "plan_pages_custom": "Type the number of pages",
    "fit_suggest_add": "Suggested photos to add (best first)",
    "fit_suggest_remove": "Suggested photos to drop (weakest first)",
    "fit_add_one": "Add",
    "fit_remove_one": "Remove",
    "fit_more": "Show more ({n} left)",
    "plan_per_page": "Photos per page",
    "plan_save": "Save the plan",
    "plan_saved": "The plan was saved: {pages}, about {per} photos on each.",
    "plan_none": "No plan yet. Choose the size above and save it.",
    "fit_short": "{n} photos short. Bring back the best of the rejected ones, or keep more by hand.",
    "fit_fit": "The number of kept photos fits your plan.",
    "fit_over": "{n} photos too many. Drop the weakest ones, or add pages to the plan.",
    "fit_add_btn": "Bring back the {n} best photos",
    "fit_remove_btn": "Drop the {n} weakest photos",
    "fit_done": "{n} photos were changed to match the plan.",
    "fit_undo": "Undo that change",
    "fit_undone": "Back to the automatic choice for {n} photos.",
    "fit_note": "A photo you kept by hand is pinned: it is never dropped automatically.",
    "goal_banner": "Plan: {kept} of {target} photos kept ({pages}, {per} per page).",
    "prog_scan": "Scanned",
    "prog_name": "Named",
    "prog_plan": "Planned",
    "prog_fit": "Count fits",
    "prog_album": "Album built",
    "prog_export": "Exported",
    "gphotos_btn": "Get photos from Google Photos",
    "gphotos_title": "Photos from Google Photos",
    "gp_tab_1": "1 · Choose a way",
    "gp_tab_2": "2 · A few photos",
    "gp_tab_3": "3 · Everything",
    "gp_tab_4": "4 · Wait",
    "gp_tab_5": "5 · Back here",
    "gp_1": (
        "**A few photos or one album?** Use Google Photos itself.\n\n"
        "**All your photos, or many albums?** Use Google's download service (it is called "
        "Takeout and it is Google's own)."
    ),
    "gp_2": (
        "In Google Photos tick the photos (or open an album), press the three dots, then "
        "**Download**. Many photos arrive as one zip file."
    ),
    "gp_3": (
        "Press **Deselect all**, tick only **Google Photos**, then **Next step**. Choose "
        "**link by email**, **export once**, **.zip** and the biggest size. Then **Create export**."
    ),
    "gp_4": (
        "Everything but a few photos: Google prepares the files, from minutes to a few days, and "
        "emails you. Download every zip file."
    ),
    "gp_5": (
        "Unzip them all into **one new folder**. Then press **Choose a folder…** in the "
        "sidebar and pick it."
    ),
    "gp_open_takeout": "Download everything (Google Takeout)",
    "gp_open_photos": "Open Google Photos",
    "gp_copy": "If a button does nothing, copy the address:",
    # ------------------------------------------- choices, windows, export
    "page_one": "one page",
    "page_many": "{n} pages",
    "cancel": "Cancel",
    "action_failed": "It did not work: {error}",
    "save_failed": "Your choices could not be saved: {error}. Check that the disk is not full and the folder is not read-only. They are kept as long as this window is open, and the next change tries again.",
    "reloaded": "This folder was changed in another window. Its latest choices were loaded.",
    "scan_synced": "{n} choices were taken over from the main folder or the day folders.",
    "undo_edit": "Undo last choice",
    "undo_edit_help": "Takes back the last keep, reject or album edit, step by step. Files on disk are not touched.",
    "edit_undone": "The last change was undone.",
    "strictness": "How strict to be",
    "strictness_help": "Lenient keeps more photos, strict rejects more. The exact numbers are under Advanced settings.",
    "strict_lenient": "Lenient",
    "strict_normal": "Normal",
    "strict_strict": "Strict",
    "strict_custom": "My own",
    "advanced": "Advanced settings",
    "few_kept": "Only {kept} of {total} photos were kept.",
    "few_kept_reason": "The most common reason: {problem} ({n}).",
    "few_kept_btn": "Be less strict",
    "few_kept_manual": "The setting is already lenient. You can restore photos one by one, or lower the numbers under Advanced settings.",
    "review_btn": "One by one",
    "review_help": "A large photo at a time. Keys: 1 keep, 2 reject, 3 undo, arrows to move. Goes over the photos that match the filters.",
    "review_title": "One by one",
    "review_progress": "Photo {i} of {n}",
    "review_keep": "Keep",
    "review_reject": "Reject",
    "review_undo": "Undo",
    "review_back": "Previous",
    "review_forward": "Next",
    "review_end": "That was the last photo. You can close this window.",
    "confirm_move": (
        "{n} files will move into the new folders. It can take a few minutes, and you will see "
        "how far it is. Everything can be put back afterwards."
    ),
    "confirm_copy": "{n} files will be copied. The originals stay. You can undo it afterwards.",
    "confirm_hardlink": "{n} hard links will be made. The originals stay. You can undo it afterwards.",
    "confirm_rename": "{n} files will be renamed on your disk. You can undo it afterwards.",
    "confirm_exif": "Stars and tags will be written into the JPEG files among your {n} photos. **This cannot be undone.** The pictures themselves do not change.",
    "confirm_rebuild": 'The album already has {n}. Building it again replaces them, including changes you made by hand. "Undo last choice" brings them back.',
    "rebuild_btn": "Build again",
    "prog_cull": "Photos picked",
    "arrange_help": "Drag a photo to change the order. Click a photo on the spot that must stay visible when it is cropped.",
    "caption_field": "Caption (printed on the photo)",
    "photo_menu": "More",
    "cover_set": "Use on the cover",
    "cover_unset": "Take off the cover",
    "focus_auto": "Automatic crop",
    "cover_help": "The title and dates. Choose a cover photo under More, next to a photo above.",
    "bleed": "Add 3 mm for trimming",
    "bleed_help": "For print shops that ask for bleed: every page is 3 mm larger on each side.",
    "missing_files": "{n} photos in the album are no longer on the disk. They will be empty frames.",
    "missing_list": "Which ones",
    "export_pdf_btn": "Save as PDF",
    "export_pdf_help": "One page per album page, ready for printing. Made by the Edge or Chrome on this computer. Your photos are not sent anywhere.",
    "export_html_help": "One file that opens in any browser.",
    "pdf_saved": "The PDF was saved to `{path}`.",
    "pdf_no_browser": "Making a PDF needs Edge or Chrome, and neither was found. Export a single file instead, open it in your browser and print it to PDF.",
    "size_a4_portrait": "A4 portrait (210 x 297 mm)",
    "size_square_20": "Square (200 x 200 mm)",
    "size_square_30": "Square (300 x 300 mm)",
    "take_me": "Take me there",
    "guide_steps_title": "From a full folder to an album",
    "guide_saved": "You can stop at any point. Everything is saved, and opening the folder again continues from there.",
    "guide_questions": "Questions",
    "guide_search": "Search the guide",
    "guide_search_hint": "Search: blurry, date, undo…",
    "guide_none": "Nothing found. Try another word.",
    "state_done": "Done",
    "state_now": "You are here",
    "guide_open_t": "Open a folder",
    "guide_open_d": "Choose the folder in the sidebar. The first scan of thousands of photos takes a few minutes.",
    "guide_cull_t": "Sort good from bad",
    "guide_cull_d": "Blurry and repeated photos are set aside. Too many or too few left? Change how strict to be.",
    "guide_plan_t": "Decide the album size",
    "guide_plan_d": "Give it a name, then choose pages and photos per page. 60 pages × 5 photos = 300.",
    "guide_fit_t": "Reach that number",
    "guide_fit_d": "One click picks the best photos, by days or by quality. Photos you kept yourself always stay.",
    "guide_build_t": "Build the pages",
    "guide_build_d": "One click lays out all the photos, with exactly the number of pages you planned.",
    "guide_export_t": "Edit and export",
    "guide_export_d": "Drag photos, write captions, choose a cover, and save a PDF that is ready to print.",
    "fact_open": "{n} photos scanned",
    "fact_cull": "{kept} kept, {out} set aside",
    "fact_plan": "{pages}, {per} photos on each",
    "fact_fit": "{kept} kept, the album needs {target}",
    "fact_build": "The album has {pages}",
    "tour_btn": "Short tour",
    "tour_title": "Welcome to PhotoSeder",
    "tour_back": "Back",
    "tour_next": "Next",
    "tour_skip": "Skip",
    "tour_done": "Let's start",
    "tour_open_t": "Start with a folder",
    "tour_open_d": "Press “Choose folder…” in the sidebar. Everything happens on your computer, and your photos are not sent anywhere.",
    "tour_strip_t": "You always know what is next",
    "tour_strip_d": "The strip at the top marks what is done and what comes next. Press a step to go straight to it.",
    "tour_cull_t": "The last word is yours",
    "tour_cull_d": "PhotoSeder suggests what to keep. You can bring back or reject any photo, and undo every choice.",
    "tour_fit_t": "From thousands to hundreds",
    "tour_fit_d": "Choose how big the album is, and the best photos are picked to fill it.",
    "tour_export_t": "An album ready to print",
    "tour_export_d": "Edit the pages and save a PDF. Need help later? Open the Guide tab at any time.",
    "guide": """
### Would you rather work one day at a time?

In tab 2, *Split into days* gives every day its own folder. Then use **Work folder by folder** in the
sidebar: open one day, scan and cull it, and press *Next*.

### How do I plan an album?

Start at the top of tab 3 (**Album**): name the album, choose how many pages it has and how many photos
go on each page. PhotoSeder shows how many photos you need and how many you have kept, and can bring
back the best rejected photos or drop the weakest ones. Press **Pin** on a photo you must keep.
When the album is built, *Sort into folders by album page* gives every page its own folder.

### What does each tab do?

**1 · Choose photos.** The scan measures each photo. Then you see numbers and a gallery.
**One by one** shows a large photo at a time: 1 keeps, 2 rejects, 3 undoes, the arrows move. Use the
filters to look at rejected photos and restore the ones that were rejected by mistake.

**2 · Tidy files.** Optional. Sorts the files into folders or gives them names. You see how it will look
before anything moves, and one button takes the last action back.

**3 · The album.** Shows the photos day by day and builds album pages from them.

**4 · Edit and save.** Drag photos into order, click a photo where the crop must stay, write captions,
choose a cover photo, and export a PDF.

### How are photos scored?

- **Sharpness** — how crisp the picture is. Low means blurry.
- **Exposure** — whether it is far too dark or too bright, and how much contrast it has.
- **Size** — how many pixels it has.
- **Open eyes** — whether the eyes of detected faces are visible. Approximate; glasses and profiles confuse it.
- **Overall score** — a number from 0 to 1 that combines the four (sharpness counts most).
- **Stars** — the score as 1 to 5 stars: 0.85+ is 5, 0.70+ is 4, 0.55+ is 3, 0.40+ is 2, lower is 1 (rejected).

### Problems shown on the picture

Each photo shows its problems as coloured labels on the picture itself: **red** for what makes a photo
get rejected (blurry, too dark, too bright, flat, repeat) and **orange** for warnings (eyes may be
closed, too small to print).
Eye detection is approximate: glasses, side views and small faces can trigger it by mistake, so you can
change how it behaves in the settings (the *Eyes* section).

### Why was a photo rejected?

- **Rejected: blurry / exposure** — too blurry, too dark or too bright, or the overall score is low.
- **Rejected: repeats** — photos that look almost the same (a burst, or the same shot taken several times). PhotoSeder
  keeps the **best one** (highest score, eyes open) and sets the others aside.
  By default only photos taken within a few seconds are compared. Turn on *Find look-alikes
  even when taken far apart* to compare every photo with every other.
- **Rejected by you** — anything you rejected by hand. Your choices are never overwritten.

### Shape and type

- **Shape** is the frame: *wide*, *tall* or *square*.
- **Type** is the content: *scenery* (no faces, sharp, wide), *portrait* (one or two big faces),
  *group* (three or more faces) and *general*. You can change the type of any photo.

### Print size and print score

From the number of pixels PhotoSeder works out the **largest print that still looks sharp**
(10x15, 13x18, A5, A4, A3 or 50x70 cm), using 150 dots per inch as the minimum.
The **print score** goes from 0 (tiny) to 1 (sharp at A3 or larger). In the album, a photo with a low
print score never gets a full page, and in a group of three the photo with the best mix of
quality and size is the big one.

### Events

A pause between photos (3 hours by default; midnight alone does not split an event) starts a new **event**. Events become folders such
as `2026-10-15_Morning`, and chapters in the album.

### The settings in the sidebar

- **Blur sensitivity** — higher rejects more photos as blurry.
- **Reject below overall score** and **exposure score** — the minimums to stay.
- **Full page from score** and **print score** — what a photo needs to get a full album page.
- **Check eyes only on faces covering at least** — faces smaller than this share of the photo are never judged
  (0 = no eye check). **Strict** also flags a face when only one eye is found.
- **Burst window** — how close in time two photos must be to count as repeats.
- **How alike photos must be** — how similar they must look.
- **Find look-alikes even when taken far apart** — compare all photos, not just neighbours in time.
- **New event after a gap** — the pause that starts a new event.

### When was a photo taken?

The date comes from the photo itself. If it holds none (WhatsApp removes it), PhotoSeder looks at the file
Google Takeout saves next to the photo, then at a date in the file name, and only then at the date of the file.

### Folder options (tab 2)

- **Limit per folder** — a folder gets at most N photos, the best ones. The rest stay where they are.
- **Rename by date and time** — `2026-10-15_09-30-12.jpg`. You can keep the old name at the end.
  Same-second photos get `_1`, `_2`.
- **Move / Copy / Hard link** — move takes the file, copy duplicates it, a hard link is a second
  name for the same file (no extra space, same disk only).

### Which files does PhotoSeder create?

- `.photoseder_state.json` — your decisions and the cached results.
- `.photoseder_journal.json` — the undo list (only while there is something to undo).
- `.photoseder_cache` — small previews. Safe to delete.
- The exported album: `.pdf`, `.html`, or the folder `PhotoSeder_Album_Portable`.
  Exported folders are left out when the photos are scanned.

### Good to know

- Folder names on disk and the EXIF keywords are in English in both languages, so a library works the
  same either way.
- EXIF writing is for JPEG only.
- Undo keeps working after you move or rename the main folder itself.
- Writing ratings into the files (EXIF) cannot be undone. The picture itself is never changed.
""",
    # ------------------------------------------- long work, tasks, help on each tab
    "job_scan": "Reading your photos",
    "job_move": "Moving the files",
    "job_copy": "Copying the files",
    "job_hardlink": "Making the links",
    "job_rename": "Renaming the files",
    "job_resume": "Finishing what was cut short",
    "job_undo": "Putting the files back",
    "job_count": "{done} of {total}",
    "job_minutes": "about {n} more minutes",
    "job_soon": "almost there",
    "job_starting": "Starting…",
    "job_wait": (
        "Working on it. There is nothing to press: the screen comes back by itself when this "
        "is done. Just keep the window open."
    ),
    "job_stop": "Stop here",
    "job_stopping": "Stopping…",
    "cut_text": (
        "**The last file action was cut short.** {done} of {total} files were handled. No "
        "photo was lost. What now?"
    ),
    "cut_resume": "Finish the {n} that are left",
    "cut_undo": "Put everything back",
    "cut_leave": "Leave it like this",
    "cut_left": "Fine, the files stay where they are now.",
    "files_done_short": "Done.",
    "files_some_failed": "{n} file(s) were not handled. See tab 2.",
    "files_failed": "Files that were not handled ({n})",
    "files_move": "✓ {n} files were moved into {folders} folder(s), inside `{where}`.",
    "files_copy": (
        "✓ {n} files were copied into {folders} folder(s), inside `{where}`. The originals stayed."
    ),
    "files_hardlink": (
        "✓ {n} links were made in {folders} folder(s), inside `{where}`. The originals stayed."
    ),
    "files_renamed": "✓ {n} files got a new name.",
    "files_next_day": (
        "You can go on here with all the photos together, or open one day at a time in the "
        'sidebar, under "Work folder by folder".'
    ),
    "undo_what": "{name}, {n} files, {when}",
    "task_day_t": "Split into days",
    "task_day_d": "A folder for each day you took photos. Good for a trip. **All** photos go in.",
    "task_cull_t": "Set the bad ones aside",
    "task_cull_d": "Photos rejected in tab 1 move to a side folder. They are **not** deleted.",
    "task_names_t": "Give names",
    "task_names_d": "Instead of `IMG_1234`: a name you choose and a number, or the date and time.",
    "task_more_t": "More options",
    "task_more_d": (
        "Folders by event, by type or by album page, collecting the best, and writing stars "
        "into the files."
    ),
    "task_pick": "Choose this",
    "task_picked": "✓ Chosen",
    "task_none": "You do not have to choose anything. Want an album? Go straight to tab 3.",
    "names_how": "Which name?",
    "names_own": "A name I choose",
    "names_own_d": "For example Paris_001, Paris_002, or a special name for one photo.",
    "names_date": "The date and time it was taken",
    "names_date_d": (
        "For example `2026-10-15_09-30-12.jpg`. The files are then always in time order."
    ),
    "more_how": "What to do?",
    "exif_short": "So that other programs see the stars too.",
    "will_move": (
        "**{n} files will move into {folders} folder(s).** No photo is deleted, and everything "
        "can be put back."
    ),
    "will_copy": "**{n} files will be copied into {folders} folder(s).** The originals stay.",
    "will_hardlink": "**{n} links will be made in {folders} folder(s).** The originals stay.",
    "will_rename": (
        "**{n} files will get a new name.** They stay in the same folder, and the names can be "
        "put back."
    ),
    "will_names": (
        'Names change to the date and time of the photo. Rather not? Turn it off under "Options".'
    ),
    "will_look": "This is how it will look:",
    "do_move": "Move {n} files",
    "do_copy": "Copy {n} files",
    "do_hardlink": "Make {n} links",
    "do_rename": "Rename {n} files",
    "confirm_yes": "Yes, start",
    "folder_main": "The main folder",
    "folder_files": "{n} files",
    "folder_names": "For example: {old} → {new}",
    "folders_more": "{n} more folders",
    "help_cull_t": "Choose which photos are worth keeping",
    "help_cull_s": "Start here",
    "help_cull_d": (
        "The computer has already gone through all the photos and set aside the blurry, dark "
        "and repeated ones. Now you go over it and correct. No file is moved or deleted here."
    ),
    "help_cull_1": "Scroll down to see the photos. A red frame means rejected.",
    "help_cull_2": 'Do not agree? Press "Reject" or "Restore" under the photo.',
    "help_cull_3": "When you are happy, go on to the album. Your choices are saved by themselves.",
    "help_organize_t": "Tidy the files on the computer",
    "help_organize_s": "Optional",
    "help_organize_d": (
        "Here you can sort the photos into folders and name them. An album does not need it: "
        "if an album is all you want, skip to tab 3."
    ),
    "help_organize_1": "Choose one of the options below.",
    "help_organize_2": "See how the folders will look. Up to here nothing has moved.",
    "help_organize_3": "Press the green button. Changed your mind? One button puts it all back.",
    "help_album_t": "Build the album",
    "help_album_s": "The album is made here",
    "help_album_d": (
        "Say how big the album is, see which photos go in, and the pages build themselves."
    ),
    "help_album_1": "Name and size: how many pages, and how many photos on a page.",
    "help_album_2": "The photos, day by day. A click takes a photo out or puts it in.",
    "help_album_3": "Press build, and see the pages.",
    "help_studio_t": "Give the album its final form",
    "help_studio_s": "The last step",
    "help_studio_d": (
        "Go page by page, fix what you do not like, and save a PDF file for the print shop."
    ),
    "help_studio_1": "Browse the pages. Drag a photo to change the order.",
    "help_studio_2": "Click a photo at the spot that must stay in the frame, and write a caption.",
    "help_studio_3": "At the bottom press save PDF. The file is saved in the photo folder.",
    "hint_cull": "**Now:** go over the photos below. Finished? Go on to the album.",
    "hint_cull_none": (
        "**Now:** no photo is kept yet. Restore some photos, or choose a more lenient level in "
        "the sidebar."
    ),
    "hint_organize": "**Now:** choose what to do with the files, or skip. This tab is optional.",
    "hint_name": "**Now:** type a name for the album.",
    "hint_plan": (
        '**Now:** choose how many pages and how many photos on a page, and press "Save the plan".'
    ),
    "hint_fit": (
        "**Now:** in part 2 decide which photos go in, until the number matches the size of "
        "the album."
    ),
    "hint_album": "**Now:** everything is ready. Press build in part 3.",
    "hint_built": "**The album is built.** The pages are below. Go on to editing and saving.",
    "hint_no_album": "**There is no album to edit yet.** Build it first.",
    "hint_export": "**Now:** go over the pages, and at the end save a PDF below.",
    "hint_done": "**The file is saved.** You can still change anything and save again.",
    "hint_guide": (
        "All the explanations in one place. The button on each card goes straight to the step."
    ),
    "hint_to_album": "To the album",
    "hint_to_studio": "To editing and saving",
    "day_in": "{n} in the album, of {total}",
    "day_all": "See all {n} photos of this day, also the ones left out",
    "day_less": "Show less",
    "pick_add": "click to put it in the album",
    "pick_drop": "click to take it out of the album",
    "pages_title": "The pages that were built",
    "page_edit": "Page {n} · edit",
    "pages_more": "{n} more pages",
    "hint_album_none": "**No photo is kept yet,** so there is nothing to build from. First choose photos.",
    "hint_to_photos": "To the photos",
}

HE: dict[str, str] = {
    # ------------------------------------------------------------- general
    "language": "שפה",
    "tagline": "ניפוי וסידור תמונות. הכול נשאר על המחשב שלך.",
    "welcome": (
        "בוחרים את התמונות הטובות, זורקים את המטושטשות והחוזרות, ממיינים לתיקיות ובונים אלבום. "
        "**הכול נשאר על המחשב.**\n\n"
        "**בשביל להתחיל:** לוחצים בסרגל הצד על **בחירת תיקייה…**"
    ),
    "no_photos": "לא נמצאו תמונות בתיקייה הזאת.",
    # ------------------------------------------------------------- sidebar
    "photo_folder": "תיקיית תמונות",
    "photo_folder_help": (
        "הדביקו את הנתיב המלא של התיקייה. תתי־תיקיות נכללות, ושמות בכל שפה עובדים. "
        "בחלונות: לחיצה על התיקייה עם הכפתור הימני תוך כדי Shift, ואז 'העתק כנתיב'."
    ),
    "photo_folder_placeholder": r"למשל C:\Photos\Trip או /home/me/Pictures/Trip",
    "browse": "בחירת תיקייה…",
    "browse_title": "בחרו את התיקייה עם התמונות",
    "browse_failed": "לא נבחרה תיקייה (או שחלון התיקיות לא נפתח). אפשר גם להדביק את הנתיב למטה.",
    "open_scan": "פתיחה וסריקה",
    "settings_now": "כרגע: נשארו {kept} מתוך {total} תמונות.",
    "settings_last": "השינוי האחרון פסל {out} והחזיר {back}.",
    "rescan": "בדיקת שינויים",
    "rescan_help": "קורא רק תמונות חדשות או ששונו, ומחיל מחדש את ההגדרות שלכם. מהיר.",
    "rescan_scratch": "סריקה מאפס",
    "rescan_scratch_help": "קורא כל תמונה מחדש ומתעלם ממה ששמור. איטי בתיקיות גדולות. הבחירות הידניות שלכם נשמרות.",
    "scan_scratch": "כל התמונות ({n}) נקראו מחדש מאפס.",
    "scan_changes": "נקראו {new} תמונות חדשות או ששונו. {same} לא השתנו.",
    "scan_nochange": "שום דבר לא השתנה בתיקייה. כל {n} התמונות נבדקו שוב לפי ההגדרות שלכם.",
    "enter_folder": "הכניסו נתיב של תיקייה שיש בה תמונות.",
    "cannot_open": "אי אפשר לפתוח את התיקייה: {error}",
    "scan_done": "הסריקה הסתיימה: {parts}.",
    "scan_moved": "{n} חוברו מחדש",
    "scan_removed": "{n} כבר לא קיימות בתיקייה",
    "unreadable_flash": "{n} קבצים לא ניתנים לקריאה (ראו לשונית 1).",
    "unreadable_title": "{n} קבצים לא ניתנים לקריאה",
    "settings_title": "הגדרות",
    "settings_intro": (
        "ההגדרות האלה קובעות מה נחשב לתמונה גרועה או חוזרת. כל שינוי פועל מיד, "
        "ושום דבר לא נקרא מחדש מהדיסק."
    ),
    "quality_section": "איכות",
    "blur": "רגישות לטשטוש",
    "blur_help": (
        "כמה התמונה צריכה להיות חדה. ערך גבוה = מחמיר יותר, ויותר תמונות ייפסלו כמטושטשות. "
        "אם תמונות טובות נפסלות, הורידו. אם מטושטשות עוברות, העלו. "
        "מצלמות שונות זו מזו, אז כדאי לנסות כמה ערכים."
    ),
    "reject_score": "פסילה מתחת לציון כללי",
    "reject_score_help": (
        "כל תמונה מקבלת ציון בין 0 ל־1 (חדות, חשיפה, גודל, עיניים פקוחות). "
        "תמונות מתחת למספר הזה נפסלות. ברירת מחדל 0.40."
    ),
    "exposure_gate": "פסילה מתחת לציון חשיפה",
    "exposure_gate_help": ("פוסל תמונות כהות מדי או בהירות מדי, גם אם הן חדות. ברירת מחדל 0.40."),
    "hero": "עמוד שלם מציון",
    "hero_help": "באלבום, נוף או דיוקן עם הציון הזה ומעלה מקבלים עמוד שלם לעצמם.",
    "hero_print": "עמוד שלם דורש ציון הדפסה של לפחות",
    "hero_print_help": (
        "לתמונה עם מעט מדי פיקסלים יש מראה רך כשמגדילים אותה לעמוד שלם. כדי לקבל עמוד משלה "
        "היא צריכה להגיע לציון הדפסה הזה (0 = זעירה, 1 = חדה גם ב־A3). פירוט בלשונית ההסבר."
    ),
    "similar_section": "תמונות חוזרות ודומות",
    "window": "חלון צילום רצף (שניות)",
    "window_help": (
        "תמונות שצולמו בתוך כמה שניות זו מזו יכולות להיחשב אותו צילום. "
        "הטובה ביותר נשארת והאחרות מופרדות הצידה."
    ),
    "hamming": "כמה התמונות צריכות להיות דומות (0 עד 16)",
    "hamming_help": (
        "כמה שונות שתי תמונות יכולות להיראות ועדיין להיחשב חוזרות. 0 = כמעט זהות, "
        "16 = די שונות. ברירת מחדל 6. העלו כדי לתפוס יותר כפילויות, "
        "הורידו אם תמונות שונות נפסלות."
    ),
    "similar_anywhere": "חיפוש תמונות דומות גם אם צולמו בזמנים רחוקים",
    "similar_anywhere_help": (
        "כבוי: משווים רק תמונות שצולמו קרוב בזמן. דלוק: משווים כל תמונה לכל השאר, "
        "אז נתפסת גם כפילות שצולמה כמה ימים אחר כך או נשמרה פעמיים. "
        "בתיקיות ענק זה קצת איטי יותר, ולפעמים הוא עלול לקבץ שתי תמונות שונות של אותו מקום."
    ),
    "gap": "אירוע חדש אחרי הפסקה של (שעות)",
    "gap_help": (
        "הפסקה כזו בין שתי תמונות פותחת אירוע חדש. אירועים משמשים לתיקיות ולפרקים באלבום."
    ),
    "scan_reread": "המדידות השמורות הגיעו מגרסה ישנה או ממזהה פנים אחר, ולכן כל התמונות נקראו מחדש.",
    "detector_YuNet": "זיהוי פנים: YuNet (מדויק).",
    "detector_Haar": (
        "זיהוי פנים: בסיסי. לזיהוי עיניים טוב יותר מריצים פעם אחת "
        "`python -m photoseder.services.face_models`."
    ),
    "detector_none": (
        "אין מזהה פנים זמין, ולכן בדיקת העיניים כבויה. מריצים פעם אחת "
        "`python -m photoseder.services.face_models` כדי להפעיל אותה."
    ),
    "settings_foot": "שינויים מוחלים מיד: הציונים מחושבים מחדש מתוך מדידות שנשמרו.",
    # ------------------------------------------------------------ tab names
    "tab_cull": "1 · בחירת תמונות",
    "tab_organize": "2 · סידור קבצים (לא חובה)",
    "tab_album": "3 · האלבום",
    "tab_studio": "4 · עריכה ושמירה",
    "tab_guide": "הסבר",
    # --------------------------------------------------------------- tab 1
    "total": "סה״כ תמונות",
    "total_help": "כל התמונות שנמצאו בתיקייה.",
    "keepers": "נבחרו",
    "keepers_help": "תמונות שעברו את כל הבדיקות (או שהחזרתם בעצמכם).",
    "rej_quality": "נפסלו: טשטוש / חשיפה",
    "rej_quality_help": "מטושטשות מדי, כהות או בהירות מדי, או עם ציון כללי נמוך.",
    "rej_dups": "נפסלו: חוזרות",
    "rej_dups_help": (
        "נשארה במקומן תמונה דומה מאוד שקיבלה ציון טוב יותר. זה הסרת הצילומים החוזרים."
    ),
    "rej_manual": "נפסלו על ידכם",
    "rej_manual_help": "תמונות שפסלתם ידנית, ותמונות שירדו כדי להגיע לגודל האלבום.",
    "stars5": "תמונות 5 כוכבים",
    "stars5_help": "הכי טובות: ציון 0.85 ומעלה.",
    "avg_score": "ציון ממוצע",
    "avg_score_help": "הציון הכללי הממוצע (0 עד 1) של התמונות שנבחרו.",
    "stats_shape": "צורת התמונות שנבחרו",
    "stats_scene": "סוג התמונות שנבחרו",
    "stats_stars": "כוכבים של התמונות שנבחרו",
    "stats_print": "גודל ההדפסה המרבי של התמונות שנבחרו",
    "stats_print_help": (
        "כמה תמונות שנבחרו אפשר להדפיס בחדות עד כל גודל מקובל. "
        "'-' אומר שהתמונה קטנה מדי אפילו ל־10x15."
    ),
    "shape_horizontal": "לרוחב",
    "shape_vertical": "לאורך",
    "shape_square": "מרובעת",
    "shape_help": "לרוחב = רחבה יותר מגבוהה. לאורך = גבוהה יותר מרחבה. זו צורת המסגרת, לא הנושא.",
    "scene_landscape": "נוף",
    "scene_portrait": "דיוקן",
    "scene_group": "קבוצה",
    "scene_general": "כללי",
    "scene_help": (
        "נוף = תמונה חדה לרוחב בלי פנים. דיוקן = פנים אחד או שניים שממלאים חלק טוב מהמסגרת. "
        "קבוצה = שלוש פנים ומעלה, או פנים קטנים. כללי = כל השאר. "
        "אפשר לשנות את הסוג בכל תמונה."
    ),
    "filters": "סינון",
    "f_show": "הצגה",
    "f_all": "כל התמונות",
    "f_keepers": "נבחרו",
    "f_heroes": "תמונות 5 כוכבים",
    "f_quality": "נפסלו: טשטוש / חשיפה",
    "f_dups": "נפסלו: חוזרות",
    "f_manual": "נפסלו על ידכם",
    "f_scene": "סוג",
    "f_all_scenes": "כל הסוגים",
    "f_shape": "צורה",
    "f_all_shapes": "כל הצורות",
    "f_stars": "לפחות כוכבים",
    "f_event": "אירוע",
    "f_all_events": "כל האירועים",
    "f_print": "אפשר להדפיס לפחות",
    "f_print_any": "כל גודל",
    "f_sort": "מיון לפי",
    "sort_time": "זמן צילום",
    "sort_best": "ציון: מהטוב לגרוע",
    "sort_worst": "ציון: מהגרוע לטוב",
    "sort_size": "גודל הדפסה: מהגדול לקטן",
    "no_match": "אין תמונות שמתאימות לסינון הזה.",
    "page_of": "עמוד {cur} מתוך {n}",
    "per_page": "תמונות בעמוד",
    "per_page_help": "כמה תמונות הגלריה מציגה בכל עמוד. אפשר להקליד מספר או להשתמש בחצים.",
    "gal_first": "הראשון",
    "gal_prev": "הקודם",
    "gal_next": "הבא",
    "gal_last": "האחרון",
    "showing": "מוצגות {a} עד {b} מתוך {c} תמונות.",
    "preview_missing": "אין תצוגה מקדימה",
    "score": "ציון {value}",
    "kept": "נבחרה",
    "kept_restored": "נבחרה (הוחזרה על ידכם)",
    "rejected": "נפסלה",
    "reject_btn": "פסילה",
    "restore_btn": "החזרה",
    "scene_field": "סוג",
    "stars_field": "כוכבים",
    "details": "פרטים",
    "detail_size": "{w} x {h} פיקסלים ({mp} מגה־פיקסל), {shape}",
    "detail_sharp": "חדות **{v}** (ערך גולמי {raw})",
    "detail_expo": "חשיפה **{v}** (כהה מדי {low}, בהיר מדי {high})",
    "detail_res": "ציון גודל **{v}**",
    "detail_faces": "פנים **{n}** ({area} מהמסגרת), עיניים פקוחות **{eyes}**",
    "detail_event": "אירוע: {event}",
    "detail_burst": "חלק מקבוצת תמונות דומות (צילום רצף)",
    "detail_print": "אפשר להדפיס בחדות עד **{size}**; ציון הדפסה **{score}**",
    "detail_print_none": "קטנה מדי להדפסה חדה אפילו ב־10x15; ציון הדפסה **{score}**",
    "reset_auto": "חזרה לאוטומטי",
    "reason_expo_over": "חשיפת יתר (חשיפה {v})",
    "reason_expo_under": "חשיפת חסר (חשיפה {v})",
    "reason_expo_low": "ניגודיות נמוכה (חשיפה {v})",
    "reason_blur": "מטושטשת (חדות {v})",
    "reason_low": "איכות כללית נמוכה (ציון {v})",
    "reason_dup": "חוזרת: נשארה תמונה דומה טובה יותר",
    "reason_dup_chosen": "חוזרת: בחרתם תמונה דומה אחרת במקומה",
    "reason_manual": "נפסלה על ידכם",
    "reason_fitted": "לא נכנסה לגודל האלבום",
    "build_as_planned": "האלבום ייבנה לפי התכנון: {pages}.",
    "prob_blurry": "מטושטשת",
    "prob_overexposed": "בהירה מדי",
    "prob_underexposed": "כהה מדי",
    "prob_low_contrast": "שטוחה, ניגודיות נמוכה",
    "prob_closed_eyes": "אולי עיניים עצומות",
    "prob_repeat": "חוזרת",
    "prob_low_res": "קטנה מדי להדפסה",
    # --------------------------------------------------------------- tab 2
    "org_header": "מה לעשות עם הקבצים?",
    "strategy": "מה לעשות",
    "mode": "מה לעשות עם הקובץ המקורי",
    "nav_title": "עבודה תיקייה אחרי תיקייה",
    "nav_text": "אחרי שמיינתם את התמונות לתיקיות לפי ימים, פותחים תיקייה אחת בכל פעם ועוברים עליה בשלבים.",
    "nav_at_home": "אתם בתיקייה הראשית. יש בה {n} תתי־תיקיות עם תמונות.",
    "nav_at": "תיקייה {i} מתוך {n}: {name} ({count} תמונות)",
    "nav_prev": "הקודמת",
    "nav_next": "הבאה",
    "nav_jump": "מעבר לתיקייה",
    "nav_main": "התיקייה הראשית ({name})",
    "eyes_section": "עיניים",
    "eyes_min": "בדיקת עיניים רק בפנים שמכסים לפחות (% מהתמונה)",
    "eyes_min_help": (
        "זיהוי העיניים גס, ולפעמים הוא מוצא 'פנים' שהם לא פנים, למשל בנוף. "
        "פנים קטנים מהאחוז הזה מהתמונה מתעלמים מהם: אין עליהם תווית והם לא מורידים את הציון. "
        "0 מכבה את בדיקת העיניים לגמרי. ברירת מחדל 4."
    ),
    "eyes_strict": "מחמיר: לסמן גם כשנמצאה רק עין אחת",
    "eyes_strict_help": (
        "כבוי: פנים מסומנים רק כשלא נמצאה אף עין, וכך עיניים עצומות קצת לא נתפסות. "
        "דלוק: עין אחת גלויה לא מספיקה."
    ),
    "st_day": "חלוקה לתיקיות לפי ימים",
    "st_day_help": "כל תמונה, גם אם נפסלה, נכנסת לתיקייה על שם היום שבו צולמה, למשל `2026-10-15`.",
    "st_cull": "הוצאת התמונות שנפסלו",
    "st_cull_help": (
        "מעביר את התמונות שנפסלו לתיקיות `_Rejected_Quality` (מטושטשות, כהות, בהירות) ו־"
        "`_Rejected_Duplicates` (חוזרות). התמונות שנבחרו נשארות במקום."
    ),
    "st_event": "מיון לתיקיות לפי אירוע ותאריך",
    "st_event_help": "תיקייה אחת לכל אירוע, עם שם כמו `2026-10-15_Morning`. מועברות רק תמונות שנבחרו.",
    "st_page": "מיון לתיקיות לפי עמוד באלבום",
    "st_page_help": (
        "תיקייה לכל עמוד באלבום, `Album_Pages/Page_01`, `Page_02` וכן הלאה, ובה התמונות של אותו "
        "עמוד. קודם בונים את האלבום (לשונית 3). נוח לשלוח עמוד אחד בכל פעם למעצב או לבית דפוס."
    ),
    "page_numbering": "מספור הקבצים לפי סדר העמוד",
    "page_numbering_help": "מוסיף 01_, 02_ ... לפני כל שם, כך שהתיקייה מציגה את התמונות כמו בעמוד.",
    "no_album_pages": "עוד אין עמודים באלבום. קודם בונים אותו בלשונית 3.",
    "st_scene": "מיון לתיקיות לפי סוג",
    "st_scene_help": "תיקיות `Landscapes`, `Portraits`, `Groups` ו־`General`. מועברות רק תמונות שנבחרו.",
    "st_best": "איסוף התמונות הטובות ביותר",
    "st_best_help": "שם את התמונות שנבחרו ודורגו ב־4 או 5 כוכבים בתיקייה בשם `Best_Of`.",
    "st_rename": "שינוי שם הקבצים לפי תאריך ושעה",
    "st_rename_help": (
        "משנה את שם כל קובץ, במקומו, לזמן הצילום שלו, למשל `2026-10-15_09-30-12.jpg`, "
        "כדי שאפשר יהיה למיין ולסנן לפי תאריך. פועל על כל התמונות, נבחרו או לא."
    ),
    "mode_move": "העברה — הקבצים עוזבים את התיקייה שלהם",
    "mode_copy": "העתקה — המקור נשאר (תופס יותר מקום)",
    "mode_link": "קישור קשיח — המקור נשאר, בלי מקום נוסף (רק באותו דיסק)",
    "mode_help": (
        "העברה היא הבחירה הרגילה. העתקה היא הבטוחה ביותר לניסיון ראשון. קישור קשיח נראה "
        "כמו עותק שני אבל לא תופס מקום. שינוי שם תמיד מתבצע במקום."
    ),
    "mode_safe": "קבצים קיימים אף פעם לא נדרסים; במקרה של התנגשות השם מקבל `_1` בסוף.",
    "options": "אפשרויות (לא חייבים לגעת)",
    "limit_on": "הגבלת מספר התמונות בכל תיקייה",
    "limit_on_help": (
        "מונע מתיקייה להתמלא ביותר מדי תמונות. נכנסות רק התמונות עם הציון הגבוה ביותר, "
        "והאחרות נשארות במקומן. לא חל על תיקיות הנפסלות."
    ),
    "limit_n": "מספר מרבי של תמונות בתיקייה",
    "limit_n_help": "למשל 30: כל תיקיית אירוע תקבל לכל היותר את 30 התמונות הטובות שלה.",
    "limit_note": "{n} תמונות יישארו בחוץ בגלל ההגבלה.",
    "rename_on": "לשנות גם את שמות הקבצים לפי תאריך ושעה",
    "rename_on_help": (
        "נותן לכל קובץ שמועבר או מועתק שם כמו `2026-10-15_09-30-12.jpg`. "
        "אם שתי תמונות צולמו באותה שנייה, השנייה מקבלת `_1`."
    ),
    "companions_on": "לכלול גם סרטונים, קובצי RAW וקובצי XMP",
    "companions_help": (
        "קבצים עם אותו שם כמו של תמונה (למשל `IMG_0001.dng` או `IMG_0001.mov` ליד "
        "`IMG_0001.jpg`) עוברים לאותה תיקייה של התמונה, ומקבלים איתה שם חדש. במיון לפי יום או "
        "אירוע, סרטונים וקובצי RAW אחרים מסודרים לפי התאריך שלהם. גם ביטול הפעולה מחזיר אותם."
    ),
    "compare_btn": "השוואה לתמונה שנשארה",
    "compare_title": "איזו להשאיר?",
    "compare_help": ("אלה צילומים מאותה רצף. התמונה מימין נשארה עכשיו. בחרו את זו שאתם מעדיפים."),
    "compare_kept": "נשארה עכשיו",
    "compare_other": "נפסלה",
    "compare_sharp": "חדות {value}",
    "compare_eyes": "עיניים פקוחות {value}",
    "compare_swap": "להשאיר דווקא את זו",
    "compare_close": "להשאיר כמו שזה",
    "compare_swapped": "ההחלפה נעשתה. הבחירה שלכם נשמרת גם אם תשנו הגדרות.",
    "compare_gone": "התמונה הזאת כבר לא חלק מרצף שיש בו תמונה שנשארה.",
    "rename_keep": "להשאיר את השם הישן בסוף",
    "rename_keep_help": "ייצור `2026-10-15_09-30-12_IMG_1234.jpg` במקום.",
    "undo_btn": "להחזיר את הפעולה האחרונה",
    "nothing_to_do": "אין כאן מה להזיז: הקבצים שמתאימים לאפשרות הזאת כבר במקום.",
    "undone_flash": "בוטל: {name} ({n} קבצים הוחזרו{extra}).",
    "undone_stuck": ", {n} לא ניתן היה להחזיר",
    "exif_header": "כתיבת דירוג ותגיות לתוך הקבצים (EXIF)",
    "exif_text": (
        "כותב את דירוג הכוכבים ואת התגיות סוג, רמת איכות ואירוע לתוך כל קובץ JPEG, כך ש־"
        "סייר הקבצים של חלונות ותוכנות צפייה רבות יכולים לחפש ולמיין לפיהם. משתנה רק בלוק "
        "המידע; התמונה עצמה לא נוגעים בה. קבצים מסוגים אחרים מדולגים."
    ),
    "exif_btn": "כתיבת דירוג ותגיות",
    "exif_progress": "כותב...",
    "exif_written": "נכתבו",
    "exif_skipped": "דולגו (לא JPEG)",
    "exif_failed": "נכשלו",
    "exif_sidecars": "קובצי צד",
    "target_label": "איפה לכתוב",
    "target_exif": "בתוך קובצי ה-JPEG",
    "target_xmp": "קובצי צד XMP",
    "target_both": "שניהם",
    "target_help": (
        "בתוך קובצי ה-JPEG: כל קובץ נכתב מחדש (רק JPEG). קובצי צד XMP הם קבצים קטנים שנשמרים "
        "ליד התמונות: הם עובדים לכל סוג (HEIC, PNG, RAW), לא נוגעים בתמונות עצמן, ו-Lightroom, "
        "Bridge ו-digiKam קוראים אותם."
    ),
    # --------------------------------------------------------------- tab 3
    "no_keepers": "עדיין אין תמונות שנבחרו. סרקו תיקייה ועברו עליה בלשונית 1.",
    "max_page": "מספר מרבי של תמונות בעמוד",
    "max_page_help": "בין 1 ל־12. עמודים עם 4 תמונות או יותר מורכבים רק מצילומי אנשים וחיי יום־יום; שאר התמונות נשארות עד 3. פחות תמונות בעמוד = תמונות גדולות יותר.",
    "chapter_breaks": "כל אירוע מתחיל בעמוד חדש",
    "chapter_breaks_help": "נותן לכל אירוע כותרת משלו ומתחיל אותו בעמוד חדש.",
    "autopilot_text": (
        "מסדר את כל {n} התמונות שנבחרו בבת אחת. "
        "התמונות ממוקמות לפי איכות, גודל וצורה: רק תמונות עם ציון גבוה שאפשר להדפיס "
        "בגדול מקבלות עמוד שלם, ובכל שלישייה הטובה ביותר היא הגדולה."
    ),
    "autopilot_btn": "לבנות את כל האלבום",
    "album_built": "האלבום נבנה: {n}. עורכים ומייצאים אותו בלשונית 4.",
    "wizard": "לבנות אירוע אחד בכל פעם",
    "wizard_text": "בונה או בונה מחדש אירוע אחד; השאר לא נוגעים בהם.",
    "col_chapter": "אירוע (חלק מיום)",
    "col_from": "התחיל",
    "col_to": "נגמר בשעה",
    "col_keepers": "תמונות שנשארו",
    "col_pages": "עמודים באלבום",
    "col_status": "נבנה כבר?",
    "built": "נבנה",
    "not_built": "לא נבנה",
    "build_this": "לבנות את האירוע הזה",
    "build_next": "לבנות את הבא שלא נבנה",
    "clear_album": "ניקוי האלבום",
    "chapter_flash": "אירוע {name}: {n}.",
    "album_cleared": "האלבום נוקה.",
    "album_status": "באלבום יש {n}",
    "album_all_placed": "; כל התמונות שנבחרו ממוקמות.",
    "album_unplaced": "; {n} תמונות שנבחרו עדיין לא ממוקמות.",
    # --------------------------------------------------------------- tab 4
    "studio_empty": "האלבום ריק. קודם בונים אותו בלשונית 3.",
    "prev": "הקודם",
    "next": "הבא",
    "page": "עמוד",
    "page_x_of": "**עמוד {n} מתוך {total}** · {template}",
    "chapter_tag": " · אירוע {name}",
    "layout": "פריסת העמוד",
    "layout_help": "פריסות שמתאימות למספר התמונות בעמוד הזה.",
    "auto_layout": "פריסה אוטומטית",
    "page_earlier": "העמוד קדימה",
    "page_later": "העמוד אחורה",
    "delete_page": "מחיקת עמוד",
    "delete_page_help": "התמונות חוזרות למאגר התמונות שלא ממוקמות.",
    "photos_on_page": "תמונות בעמוד הזה",
    "page_n": "עמוד {n}",
    "slot": "מקום {n}",
    "earlier": "קדימה",
    "later": "אחורה",
    "move_to": "להעביר אל",
    "no_free_page": "אין עמוד עם מקום פנוי",
    "move": "העברה",
    "remove": "הסרה",
    "unused": "תמונות שלא באלבום ({n})",
    "pool_photo": "תמונה",
    "add_here": "הוספה לעמוד הזה",
    "new_page_after": "עמוד חדש אחרי הזה",
    "all_placed": "כל התמונות שנבחרו נמצאות באלבום.",
    "export_header": "ייצוא להדפסה",
    "album_title": "כותרת האלבום",
    "default_title": "האלבום שלי",
    "page_format": "גודל העמוד",
    "file_name": "שם הקובץ",
    "embed": "לשים את התמונות בתוך הקובץ",
    "embed_help": "דלוק: קובץ אחד שלם. כבוי: הקובץ מצביע על התמונות שלכם ויישבר אם הן יזוזו.",
    "crop": "לחתוך תמונות כדי למלא את המסגרת",
    "crop_help": "כבוי: מוצגת התמונה כולה עם רווח לבן סביבה.",
    "cover": "להוסיף עמוד שער",
    "rename_mode": "מה לשנות",
    "rename_mode_one": "תמונה אחת",
    "rename_mode_many": "הרבה תמונות",
    "rename_pick": "תמונה",
    "rename_new": "שם חדש (בלי הסיומת)",
    "rename_prefix": "שם לכולן (למשל פריז)",
    "rename_start": "מספר ראשון",
    "rename_only_kept": "רק התמונות שנשארו",
    "rename_need_prefix": "כתבו שם, למשל פריז, ותקבלו פריז_001, פריז_002...",
    "rename_same": "אין מה לשנות: השמות כבר כך.",
    "rename_will": "{n} קבצים ישנו שם:",
    "rename_col_old": "השם עכשיו",
    "rename_col_new": "השם החדש",
    "rename_more": "ועוד {n}.",
    "rename_btn": "לשנות שמות",
    "spreads": "להציג שני עמודים יחד",
    "spreads_help": "כמו ספר פתוח: שני עמודים זה ליד זה במסך. ההדפסה לא משתנה.",
    "lone_first": "העמוד הראשון לבד",
    "lone_last": "העמוד האחרון לבד",
    "fit_unit": "לבחור לפי",
    "fit_unit_day": "ימים שלמים",
    "fit_unit_event": "חלקי יום",
    "export_btn": "קובץ אחד (HTML)",
    "rendering": "בונה את האלבום...",
    "export_failed": "הייצוא נכשל: {error}",
    "export_saved": "האלבום נשמר ב־`{path}` ({mb} מ״ב).",
    "export_tip": (
        "פתחו את הקובץ בדפדפן והדפיסו (Ctrl/Cmd + P), ובחרו 'שמירה כ־PDF'. "
        "הגדירו שוליים 'ללא' והפעילו 'גרפיקת רקע'."
    ),
    "download_copy": "הורדת עותק",
    "print_dpi": "רזולוציית הדפסה (dpi)",
    "print_dpi_help": "300 להדפסה חדה, 150 לתיקייה קטנה יותר.",
    "captions": "תאריך ושם על תמונות בלי כיתוב",
    "badges": "סימוני איכות",
    "badges_help": "מסמן תמונות שהרזולוציה שלהן נמוכה מדי להדפסה טובה.",
    "quality_excellent": "מצוין (300+ dpi)",
    "quality_good": "טוב (150-300 dpi)",
    "quality_low": "נמוך (מתחת ל-150 dpi)",
    "quality_low_list": "{n} תמונות עלולות לצאת מטושטשות",
    "quality_row": "עמוד {page}: {name} - {dpi} dpi",
    "export_portable_btn": "תיקייה עם אלבום ותמונות",
    "export_portable_help": "תיקייה עם קובץ האלבום ותיקיית תמונות; אפשר להעתיק לכל מקום.",
    "portable_saved": "תיקיית האלבום הנייד נשמרה ב־`{path}`.",
    "err_only_keepers": "אפשר לשים באלבום רק תמונות שנבחרו.",
    "err_page_full": "בעמוד יש מקום לכל היותר ל־{n} תמונות.",
    "err_template_small": "בפריסה הזאת יש מקום לפחות תמונות ממה שיש בעמוד.",
    "err_no_pages": "באלבום עדיין אין עמודים; קודם בונים אותו.",
    # ------------------------------------------------------ enum labels
    "tpl_hero_single": "תמונה גדולה אחת",
    "tpl_duo_vertical": "שתיים זו לצד זו",
    "tpl_duo_horizontal": "שתיים זו מעל זו",
    "tpl_trio_feature": "שלוש, אחת גדולה",
    "tpl_quad_grid": "ארבע ברשת",
    "tpl_five_feature": "חמש, אחת גדולה",
    "tpl_six_grid": "שש ברשת",
    "tpl_grid_8": "שמונה ברשת",
    "tpl_grid_9": "תשע ברשת",
    "tpl_grid_10": "עשר ברשת",
    "tpl_grid_12": "שתים עשרה ברשת",
    "size_a4_landscape": "A4 לרוחב (297 x 210 מ״מ)",
    "size_square": "מרובע (210 x 210 מ״מ)",
    # --------------------------------------------------------------- guide
    # ---------------------------------------------------------------- plan
    "plan_header": "א · שם וגודל",
    "fit_header": "ב · התמונות שנכנסות",
    "build_header": "ג · בניית העמודים",
    "plan_summary": "{pages} × {per} תמונות = {needed} תמונות. נשארו עד עכשיו: {kept}.",
    "plan_next_fit": "עכשיו מחליטים אילו תמונות נכנסות, כאן למטה.",
    "fit_needs_plan": "אלה התמונות שנשארו. קבעו למעלה את גודל האלבום, ונגיד כמה מהן נכנסות.",
    "fit_mode": "איך רוצים לבחור?",
    "fit_mode_days": "לפי ימים",
    "fit_mode_quality": "לפי איכות התמונות",
    "fit_days_help": (
        "אלה התמונות שבאלבום עכשיו, יום אחרי יום. לחיצה על תמונה מוציאה אותה. ליד כל יום אפשר "
        "לכתוב כמה תמונות להשאיר, והטובות ביותר של היום נבחרות."
    ),
    "day_keep": "להשאיר",
    "day_total": "בחרתם {total} תמונות. האלבום צריך {target}.",
    "day_apply": "לבחור לפי המספרים האלה",
    "fit_nothing": "אין מה להציע: מספר התמונות כבר מתאים לתכנון.",
    "pin_btn": "נעילה",
    "pin_help": "משאיר את התמונה ידנית: היא לא תיפול אוטומטית, גם כשמקצרים את האלבום לגודל שבחרתם.",
    "plan_intro": "נותנים שם לאלבום, ובוחרים כמה עמודים וכמה תמונות בכל עמוד.",
    "plan_name": "שם האלבום",
    "plan_name_help": "יופיע על השער ובשמות הקבצים.",
    "plan_pages": "מספר עמודים",
    "plan_pages_other": "מספר אחר...",
    "plan_pages_custom": "מקלידים כמה עמודים",
    "fit_suggest_add": "תמונות מומלצות להוספה (הטובות קודם)",
    "fit_suggest_remove": "תמונות מומלצות להסרה (החלשות קודם)",
    "fit_add_one": "הוספה",
    "fit_remove_one": "הסרה",
    "fit_more": "עוד ({n} נשארו)",
    "plan_per_page": "תמונות בעמוד",
    "plan_save": "שמירת התכנון",
    "plan_saved": "התכנון נשמר: {pages}, בערך {per} תמונות בכל אחד.",
    "plan_none": "עוד אין תכנון. בחרו למעלה את הגודל ושמרו.",
    "fit_short": "חסרות {n} תמונות. אפשר להחזיר את הטובות מבין הדחויות, או לבחור עוד ידנית.",
    "fit_fit": "מספר התמונות שנשארו מתאים לתכנון.",
    "fit_over": "יש {n} תמונות יותר מדי. אפשר להוריד את החלשות, או להוסיף עמודים לתכנון.",
    "fit_add_btn": "החזרת {n} התמונות הטובות ביותר",
    "fit_remove_btn": "הורדת {n} התמונות החלשות ביותר",
    "fit_done": "{n} תמונות שונו כדי להתאים לתכנון.",
    "fit_undo": "ביטול השינוי",
    "fit_undone": "{n} תמונות חזרו לבחירה האוטומטית.",
    "fit_note": "תמונה ששמרתם ידנית נעולה: היא לא תיפול אוטומטית.",
    "goal_banner": "תכנון: נשארו {kept} מתוך {target} תמונות ({pages}, {per} בעמוד).",
    "prog_scan": "נסרק",
    "prog_name": "יש שם",
    "prog_plan": "יש תכנון",
    "prog_fit": "הכמות מתאימה",
    "prog_album": "האלבום נבנה",
    "prog_export": "יוצא",
    "gphotos_btn": "הורדת תמונות מגוגל תמונות",
    "gphotos_title": "תמונות מגוגל תמונות",
    "gp_tab_1": "1 · בחירת דרך",
    "gp_tab_2": "2 · כמה תמונות",
    "gp_tab_3": "3 · הכול",
    "gp_tab_4": "4 · המתנה",
    "gp_tab_5": "5 · חזרה לכאן",
    "gp_1": (
        "**כמה תמונות או אלבום אחד?** משתמשים בגוגל תמונות עצמו.\n\n"
        "**כל התמונות, או הרבה אלבומים?** משתמשים בשירות ההורדה של גוגל (קוראים לו "
        "Takeout, והוא של גוגל עצמה)."
    ),
    "gp_2": (
        "בגוגל תמונות מסמנים את התמונות (או פותחים אלבום), לוחצים על שלוש הנקודות ואז "
        "**הורדה**. הרבה תמונות מגיעות כקובץ zip אחד."
    ),
    "gp_3": (
        "לוחצים **ביטול הבחירה בהכול**, מסמנים רק **Google Photos**, ואז **השלב הבא**. בוחרים "
        "**קישור במייל**, **ייצוא חד־פעמי**, סוג **zip.** והגודל הגדול ביותר. ואז **יצירת ייצוא**."
    ),
    "gp_4": (
        "בהורדה של הכול: גוגל מכינה את הקבצים, מכמה דקות עד כמה ימים, ושולחת מייל. מורידים את "
        "כל קבצי ה־zip."
    ),
    "gp_5": (
        "פותחים את כולם ל**תיקייה חדשה אחת**. אחר כך לוחצים בסרגל הצד על **בחירת תיקייה…** "
        "ובוחרים אותה."
    ),
    "gp_open_takeout": "הורדת הכול (Google Takeout)",
    "gp_open_photos": "פתיחת גוגל תמונות",
    "gp_copy": "אם כפתור לא עושה כלום, מעתיקים את הכתובת:",
    # ------------------------------------------- choices, windows, export
    "page_one": "עמוד אחד",
    "page_many": "{n} עמודים",
    "cancel": "ביטול",
    "action_failed": "הפעולה לא הצליחה: {error}",
    "save_failed": "הבחירות שלכם לא נשמרו: {error}. בדקו שהדיסק לא מלא ושמותר לכתוב בתיקייה. הן נשמרות כל עוד החלון פתוח, והשינוי הבא ינסה שוב.",
    "reloaded": "התיקייה הזאת שונתה בחלון אחר. נטענו הבחירות האחרונות משם.",
    "scan_synced": "{n} בחירות הובאו מהתיקייה הראשית או מתיקיות הימים.",
    "undo_edit": "ביטול הבחירה האחרונה",
    "undo_edit_help": "מחזיר צעד אחרי צעד את הבחירה, הפסילה או עריכת האלבום האחרונה. לא נוגע בקבצים.",
    "edit_undone": "השינוי האחרון בוטל.",
    "strictness": "כמה להחמיר",
    "strictness_help": "מקל משאיר יותר תמונות, מחמיר פוסל יותר. המספרים המדויקים נמצאים בהגדרות המתקדמות.",
    "strict_lenient": "מקל",
    "strict_normal": "רגיל",
    "strict_strict": "מחמיר",
    "strict_custom": "מותאם",
    "advanced": "הגדרות מתקדמות",
    "few_kept": "נשארו רק {kept} מתוך {total} תמונות.",
    "few_kept_reason": "הסיבה הנפוצה: {problem} ({n}).",
    "few_kept_btn": "להחמיר פחות",
    "few_kept_manual": "ההגדרה כבר מקלה. אפשר להחזיר תמונות אחת אחת, או להוריד את המספרים בהגדרות המתקדמות.",
    "review_btn": "אחת אחת",
    "review_help": "תמונה גדולה בכל פעם. מקשים: 1 להשאיר, 2 לפסול, 3 לבטל, חצים לדפדוף. עובר על התמונות שמתאימות לסינון.",
    "review_title": "אחת אחת",
    "review_progress": "תמונה {i} מתוך {n}",
    "review_keep": "להשאיר",
    "review_reject": "לפסול",
    "review_undo": "ביטול",
    "review_back": "הקודמת",
    "review_forward": "הבאה",
    "review_end": "זו הייתה התמונה האחרונה. אפשר לסגור את החלון.",
    "confirm_move": (
        "{n} קבצים יעברו לתיקיות החדשות. זה יכול לקחת כמה דקות, ותראו כמה כבר עבר. אפשר להחזיר "
        "הכול אחר כך."
    ),
    "confirm_copy": "{n} קבצים יועתקו. המקור נשאר במקומו. אפשר לבטל אחר כך.",
    "confirm_hardlink": "ייווצרו {n} קישורים קשיחים. המקור נשאר במקומו. אפשר לבטל אחר כך.",
    "confirm_rename": "{n} קבצים ישנו שם בדיסק. אפשר לבטל אחר כך.",
    "confirm_exif": "הכוכבים והתגיות ייכתבו לתוך קובצי ה־JPEG מבין {n} התמונות. **את זה אי אפשר לבטל.** התמונות עצמן לא משתנות.",
    "confirm_rebuild": 'באלבום כבר יש {n}. בנייה מחדש מחליפה אותם, כולל שינויים שעשיתם ידנית. "ביטול הבחירה האחרונה" מחזיר אותם.',
    "rebuild_btn": "לבנות מחדש",
    "prog_cull": "נבחרו תמונות",
    "arrange_help": "גוררים תמונה כדי לשנות את הסדר. לוחצים על תמונה בנקודה שחייבת להישאר כשחותכים אותה.",
    "caption_field": "כיתוב (מודפס על התמונה)",
    "photo_menu": "עוד",
    "cover_set": "לשים בשער",
    "cover_unset": "להוריד מהשער",
    "focus_auto": "חיתוך אוטומטי",
    "cover_help": 'הכותרת והתאריכים. תמונת שער בוחרים בתפריט "עוד" ליד תמונה למעלה.',
    "bleed": "להוסיף 3 מ״מ לחיתוך",
    "bleed_help": "לבתי דפוס שמבקשים שוליים לחיתוך: כל עמוד גדול ב־3 מ״מ מכל צד.",
    "missing_files": "{n} תמונות מהאלבום כבר לא נמצאות בדיסק. הן יופיעו כמסגרות ריקות.",
    "missing_list": "אילו",
    "export_pdf_btn": "שמירת PDF",
    "export_pdf_help": "עמוד לכל עמוד באלבום, מוכן להדפסה. נוצר בעזרת הדפדפן שבמחשב. התמונות לא נשלחות לשום מקום.",
    "export_html_help": "קובץ אחד שנפתח בכל דפדפן.",
    "pdf_saved": "ה־PDF נשמר ב־`{path}`.",
    "pdf_no_browser": "ליצירת PDF צריך את הדפדפן אדג׳ או כרום, והם לא נמצאו. אפשר לייצא קובץ אחד, לפתוח אותו בדפדפן ולהדפיס ל־PDF.",
    "size_a4_portrait": "A4 לאורך (210 x 297 מ״מ)",
    "size_square_20": "מרובע (200 x 200 מ״מ)",
    "size_square_30": "מרובע (300 x 300 מ״מ)",
    "take_me": "קח אותי לשם",
    "guide_steps_title": "מתיקייה מלאה לאלבום",
    "guide_saved": "אפשר לעצור בכל שלב. הכול נשמר, ופתיחה חוזרת של התיקייה ממשיכה מאותו מקום.",
    "guide_questions": "שאלות",
    "guide_search": "חיפוש בהסבר",
    "guide_search_hint": "חיפוש: מטושטשת, תאריך, ביטול…",
    "guide_none": "לא נמצא כלום. נסו מילה אחרת.",
    "state_done": "בוצע",
    "state_now": "אתם כאן",
    "guide_open_t": "פותחים תיקייה",
    "guide_open_d": "בוחרים את התיקייה בסרגל הצד. הסריקה הראשונה של אלפי תמונות לוקחת כמה דקות.",
    "guide_cull_t": "מפרידים טובות מגרועות",
    "guide_cull_d": "תמונות מטושטשות וחוזרות עוברות הצידה. נשארו יותר מדי או פחות מדי? משנים כמה להחמיר.",
    "guide_plan_t": "קובעים את גודל האלבום",
    "guide_plan_d": "נותנים שם, ובוחרים כמה עמודים וכמה תמונות בעמוד. 60 עמודים × 5 תמונות = 300.",
    "guide_fit_t": "מגיעים למספר הזה",
    "guide_fit_d": "לחיצה אחת בוחרת את הטובות ביותר, לפי ימים או לפי איכות. מה ששמרתם בעצמכם תמיד נשאר.",
    "guide_build_t": "בונים את העמודים",
    "guide_build_d": "לחיצה אחת מסדרת את כל התמונות, בדיוק במספר העמודים שתכננתם.",
    "guide_export_t": "עורכים ומייצאים",
    "guide_export_d": "גוררים תמונות, כותבים כיתובים, בוחרים שער ושומרים PDF מוכן להדפסה.",
    "fact_open": "נסרקו {n} תמונות",
    "fact_cull": "נשארו {kept}, הופרדו {out}",
    "fact_plan": "{pages}, {per} תמונות בכל אחד",
    "fact_fit": "נשארו {kept}, האלבום צריך {target}",
    "fact_build": "באלבום יש {pages}",
    "tour_btn": "סיור קצר",
    "tour_title": "ברוכים הבאים ל־PhotoSeder",
    "tour_back": "הקודם",
    "tour_next": "הבא",
    "tour_skip": "דילוג",
    "tour_done": "מתחילים",
    "tour_open_t": "מתחילים מתיקייה",
    "tour_open_d": "לוחצים בסרגל הצד על ״בחירת תיקייה…״. הכול קורה על המחשב שלכם, והתמונות לא נשלחות לשום מקום.",
    "tour_strip_t": "תמיד יודעים מה הלאה",
    "tour_strip_d": "הפס שלמעלה מסמן מה כבר נעשה ומה הצעד הבא. לחיצה על שלב מעבירה ישר אליו.",
    "tour_cull_t": "המילה האחרונה שלכם",
    "tour_cull_d": "PhotoSeder מציע מה להשאיר. אפשר להחזיר או לפסול כל תמונה, ולבטל כל בחירה.",
    "tour_fit_t": "מאלפים למאות",
    "tour_fit_d": "בוחרים כמה גדול האלבום, והתמונות הטובות ביותר נבחרות כדי למלא אותו.",
    "tour_export_t": "אלבום מוכן להדפסה",
    "tour_export_d": "עורכים את העמודים ושומרים PDF. צריכים עזרה בהמשך? לשונית ההסבר תמיד פתוחה.",
    "guide": """
### מעדיפים לעבוד יום אחרי יום?

בלשונית 2, *לחלק לימים* שם כל יום בתיקייה משלו. אחר כך משתמשים ב**עבודה תיקייה אחרי תיקייה**
בסרגל הצד: פותחים יום אחד, סורקים וממיינים אותו, ולוחצים על *הבאה*.

### איך מתכננים אלבום?

מתחילים בראש לשונית 3 (**אלבום**): נותנים שם, ובוחרים כמה עמודים יהיו וכמה תמונות בכל עמוד.
PhotoSeder מראה כמה תמונות צריך וכמה נשארו, ויכול להחזיר את הטובות מבין הדחויות או להוריד את
החלשות. תמונה שחייבת להישאר אפשר לנעול בלחיצה על **נעילה**. אחרי שהאלבום נבנה, המיון
*לתיקיות לפי עמוד באלבום* נותן לכל עמוד תיקייה משלו.

### מה עושים בכל לשונית?

**1 · בחירת תמונות.** הסריקה מודדת כל תמונה. אחר כך רואים מספרים וגלריה.
**אחת אחת** מציג תמונה גדולה בכל פעם: 1 משאיר, 2 פוסל, 3 מבטל, והחצים מדפדפים. בעזרת
הסינון אפשר לראות את התמונות שנפסלו ולהחזיר את אלה שנפסלו בטעות.

**2 · סידור קבצים.** לא חובה. מחלק את הקבצים לתיקיות או נותן להם שמות. רואים איך זה ייראה
לפני שמשהו זז, וכפתור אחד מחזיר את הפעולה האחרונה.

**3 · האלבום.** מראה את התמונות יום אחרי יום, ובונה מהן עמודים.

**4 · עריכה ושמירה.** גוררים תמונות לסדר הרצוי, לוחצים על תמונה במקום שהחיתוך חייב לשמור,
כותבים כיתובים, בוחרים תמונת שער ומייצאים PDF.

### איך התמונות מקבלות ציון?

- **חדות** — כמה התמונה חדה. נמוך = מטושטשת.
- **חשיפה** — אם היא כהה מדי או בהירה מדי, וכמה ניגודיות יש בה.
- **גודל** — כמה פיקסלים יש בה.
- **עיניים פקוחות** — אם העיניים של הפנים שזוהו נראות. זה בקירוב; משקפיים ופרופיל מבלבלים אותו.
- **ציון כללי** — מספר בין 0 ל־1 שמשלב את הארבעה (החדות הכי חשובה).
- **כוכבים** — הציון כ־1 עד 5 כוכבים: 0.85 ומעלה = 5, 0.70 ומעלה = 4, 0.55 ומעלה = 3, 0.40 ומעלה = 2, מתחת = 1 (נפסלה).

### בעיות שמסומנות על התמונה

כל תמונה מציגה את הבעיות שלה כתוויות צבעוניות על התמונה עצמה: **באדום** מה שגורם לפסילה (מטושטשת,
כהה מדי, בהירה מדי, שטוחה, חוזרת) ו**בכתום** אזהרות (אולי עיניים עצומות, קטנה מדי להדפסה). זיהוי העיניים בקירוב: משקפיים, צד הפנים ופנים קטנים
עלולים להפעיל אותו בטעות, ולכן אפשר לשנות את ההתנהגות שלו בהגדרות (החלק *עיניים*).

### למה תמונה נפסלה?

- **נפסלו: טשטוש / חשיפה** — מטושטשות מדי, כהות או בהירות מדי, או עם ציון כללי נמוך.
- **נפסלו: חוזרות** — תמונות שנראות כמעט אותו דבר (צילום רצף, או אותו צילום כמה פעמים).
  PhotoSeder משאיר את **הטובה ביותר** (הציון הגבוה, העיניים פקוחות) ומפריד הצידה את האחרות.
  כברירת מחדל משווים רק תמונות שצולמו בתוך כמה שניות. הפעילו
  *חיפוש תמונות דומות גם אם צולמו בזמנים רחוקים* כדי להשוות כל תמונה לכל השאר.
- **נפסלו על ידכם** — כל מה שפסלתם ביד. ההחלטות שלכם אף פעם לא נדרסות.

### צורה וסוג

- **צורה** היא המסגרת: *לרוחב*, *לאורך* או *מרובעת*.
- **סוג** הוא התוכן: *נוף* (בלי פנים, חדה, לרוחב), *דיוקן* (פנים אחד או שניים גדולים),
  *קבוצה* (שלוש פנים ומעלה) ו*כללי*. אפשר לשנות את הסוג של כל תמונה.

### גודל הדפסה וציון הדפסה

ממספר הפיקסלים PhotoSeder מחשב מהי **ההדפסה הגדולה ביותר שעדיין נראית חדה**
(10x15, 13x18, A5, A4, A3 או 50x70 ס״מ), כשהמינימום הוא 150 נקודות לאינץ׳.
**ציון ההדפסה** נע מ־0 (זעירה) עד 1 (חדה ב־A3 ומעלה). באלבום, תמונה עם ציון הדפסה נמוך
אף פעם לא מקבלת עמוד שלם, ובשלישייה התמונה עם השילוב הטוב ביותר של איכות וגודל היא הגדולה.

### אירועים

הפסקה בין תמונות (ברירת מחדל 3 שעות; חצות לבדה לא מפצלת אירוע) פותחת **אירוע** חדש. אירועים הופכים לתיקיות
כמו `2026-10-15_Morning` ולפרקים באלבום.

### ההגדרות בסרגל הצד

- **רגישות לטשטוש** — ערך גבוה פוסל יותר תמונות כמטושטשות.
- **פסילה מתחת לציון כללי** ו**ציון חשיפה** — המינימום כדי להישאר.
- **עמוד שלם מציון** ו**ציון הדפסה** — מה תמונה צריכה כדי לקבל עמוד שלם באלבום.
- **בדיקת עיניים רק בפנים שמכסים לפחות** — פנים קטנים מהאחוז הזה מהתמונה לא נבדקים
  (0 = בלי בדיקת עיניים). **מחמיר** מסמן גם כשנמצאה רק עין אחת.
- **חלון צילום רצף** — כמה קרוב בזמן שתי תמונות צריכות להיות כדי להיחשב חוזרות.
- **כמה התמונות צריכות להיות דומות** — עד כמה הן צריכות להיראות דומות.
- **חיפוש תמונות דומות גם אם צולמו בזמנים רחוקים** — משווה את כל התמונות, לא רק שכנות בזמן.
- **אירוע חדש אחרי הפסקה** — ההפסקה שפותחת אירוע חדש.

### מתי התמונה צולמה?

התאריך נלקח מהתמונה עצמה. אם אין בה תאריך (ווטסאפ מוחק אותו), PhotoSeder מחפש בקובץ ש־Google Takeout שומר
ליד התמונה, אחר כך תאריך בשם הקובץ, ורק בסוף משתמש בתאריך של הקובץ.

### אפשרויות התיקיות (לשונית 2)

- **הגבלה לכל תיקייה** — בתיקייה יהיו לכל היותר N תמונות, הטובות ביותר. השאר נשארות במקומן.
- **שינוי שם לפי תאריך ושעה** — `2026-10-15_09-30-12.jpg`. אפשר להשאיר את השם הישן בסוף.
  תמונות מאותה שנייה מקבלות `_1`, `_2`.
- **העברה / העתקה / קישור קשיח** — העברה לוקחת את הקובץ, העתקה משכפלת אותו, קישור קשיח הוא
  שם שני לאותו קובץ (בלי מקום נוסף, רק באותו דיסק).

### אילו קבצים PhotoSeder יוצר בתיקייה?

- `.photoseder_state.json` — ההחלטות שלכם והתוצאות שנשמרו.
- `.photoseder_journal.json` — רשימת הביטול (רק כשיש מה לבטל).
- `.photoseder_cache` — תצוגות קטנות. אפשר למחוק.
- האלבום המיוצא: `.pdf`, `.html`, או התיקייה `PhotoSeder_Album_Portable`.
  בסריקה מדלגים על תיקיות של אלבום מיוצא.

### טוב לדעת

- שמות התיקיות בדיסק ותגיות ה־EXIF נשארים באנגלית בשתי השפות, כך שספרייה עובדת אותו דבר בכל שפה.
- כתיבת EXIF היא ל־JPEG בלבד.
- הביטול ממשיך לעבוד גם אחרי שמעבירים את התיקייה הראשית או משנים את שמה.
- כתיבת דירוג לתוך הקבצים (EXIF) אי אפשר לבטל. בתמונה עצמה לא נוגעים אף פעם.
""",
    # ------------------------------------------- long work, tasks, help on each tab
    "job_scan": "קורא את התמונות",
    "job_move": "מעביר את הקבצים",
    "job_copy": "מעתיק את הקבצים",
    "job_hardlink": "יוצר קישורים",
    "job_rename": "משנה שמות",
    "job_resume": "משלים את מה שנעצר באמצע",
    "job_undo": "מחזיר את הקבצים למקום",
    "job_count": "{done} מתוך {total}",
    "job_minutes": "עוד בערך {n} דקות",
    "job_soon": "עוד רגע",
    "job_starting": "מתחיל…",
    "job_wait": (
        "עובדים על זה. לא צריך ללחוץ על כלום: כשזה ייגמר, המסך יחזור לבד. רק לא לסגור את החלון."
    ),
    "job_stop": "לעצור כאן",
    "job_stopping": "עוצר…",
    "cut_text": (
        "**הפעולה האחרונה על הקבצים נעצרה באמצע.** טופלו {done} מתוך {total} קבצים. שום תמונה "
        "לא אבדה. מה לעשות?"
    ),
    "cut_resume": "להשלים את {n} שנשארו",
    "cut_undo": "להחזיר הכול לאיך שהיה",
    "cut_leave": "להשאיר ככה",
    "cut_left": "בסדר, הקבצים נשארים איפה שהם עכשיו.",
    "files_done_short": "הסתיים.",
    "files_some_failed": "{n} קבצים לא טופלו. הפירוט בלשונית 2.",
    "files_failed": "קבצים שלא טופלו ({n})",
    "files_move": "✓ {n} קבצים הועברו ל־{folders} תיקיות, בתוך `{where}`.",
    "files_copy": "✓ {n} קבצים הועתקו ל־{folders} תיקיות, בתוך `{where}`. המקור נשאר במקומו.",
    "files_hardlink": "✓ נוצרו {n} קישורים ב־{folders} תיקיות, בתוך `{where}`. המקור נשאר במקומו.",
    "files_renamed": "✓ {n} קבצים קיבלו שם חדש.",
    "files_next_day": (
        "אפשר להמשיך כאן עם כל התמונות יחד, או לפתוח יום אחד בכל פעם בסרגל הצד, תחת ״עבודה "
        "תיקייה אחרי תיקייה״."
    ),
    "undo_what": "{name}, {n} קבצים, {when}",
    "task_day_t": "לחלק לימים",
    "task_day_d": "תיקייה לכל יום שבו צילמתם. טוב לטיול או לחופשה. נכנסות **כל** התמונות.",
    "task_cull_t": "להוציא את הגרועות",
    "task_cull_d": "התמונות שנפסלו בלשונית 1 עוברות לתיקייה צדדית. הן **לא** נמחקות.",
    "task_names_t": "לתת שמות",
    "task_names_d": "במקום `IMG_1234`: שם שבחרתם ומספר, או התאריך והשעה.",
    "task_more_t": "עוד אפשרויות",
    "task_more_d": (
        "חלוקה לפי אירוע, לפי סוג או לפי עמוד באלבום, איסוף הטובות, וכתיבת כוכבים בקבצים."
    ),
    "task_pick": "לבחור בזה",
    "task_picked": "✓ נבחר",
    "task_none": "לא חייבים לבחור כלום. רוצים אלבום? אפשר לעבור ישר ללשונית 3.",
    "names_how": "איזה שם לתת?",
    "names_own": "שם שאני בוחר",
    "names_own_d": "למשל פריז_001, פריז_002, או שם מיוחד לתמונה אחת.",
    "names_date": "התאריך והשעה של הצילום",
    "names_date_d": "למשל `2026-10-15_09-30-12.jpg`. ככה הקבצים מסודרים תמיד לפי הזמן.",
    "more_how": "מה לעשות?",
    "exif_short": "כדי שגם תוכנות אחרות יראו את הכוכבים.",
    "will_move": "**{n} קבצים יעברו ל־{folders} תיקיות.** שום תמונה לא נמחקת, ואפשר להחזיר הכול.",
    "will_copy": "**{n} קבצים יועתקו ל־{folders} תיקיות.** המקור נשאר במקומו.",
    "will_hardlink": "**ייווצרו {n} קישורים ב־{folders} תיקיות.** המקור נשאר במקומו.",
    "will_rename": "**{n} קבצים יקבלו שם חדש.** הם נשארים באותה תיקייה, ואפשר להחזיר את השמות.",
    "will_names": "השמות ישתנו לתאריך ולשעה של הצילום. לא רוצים? מבטלים ב״אפשרויות״.",
    "will_look": "ככה זה ייראה:",
    "do_move": "להעביר {n} קבצים",
    "do_copy": "להעתיק {n} קבצים",
    "do_hardlink": "ליצור {n} קישורים",
    "do_rename": "לשנות {n} שמות",
    "confirm_yes": "כן, להתחיל",
    "folder_main": "התיקייה הראשית",
    "folder_files": "{n} קבצים",
    "folder_names": "למשל: {old} ← {new}",
    "folders_more": "עוד {n} תיקיות",
    "help_cull_t": "בוחרים אילו תמונות שוות להישאר",
    "help_cull_s": "מתחילים כאן",
    "help_cull_d": (
        "המחשב כבר עבר על כל התמונות והפריד את המטושטשות, הכהות והכפולות. עכשיו אתם עוברים על "
        "זה ומתקנים. שום קובץ לא זז ולא נמחק כאן."
    ),
    "help_cull_1": "גוללים למטה ורואים את התמונות. מסגרת אדומה = נפסלה.",
    "help_cull_2": "לא מסכימים? לוחצים על ״פסילה״ או ״החזרה״ מתחת לתמונה.",
    "help_cull_3": "כשמרוצים, ממשיכים לאלבום. הבחירות נשמרות לבד.",
    "help_organize_t": "מסדרים את הקבצים במחשב",
    "help_organize_s": "לא חובה",
    "help_organize_d": (
        "כאן אפשר לחלק את התמונות לתיקיות ולתת להן שמות. לאלבום זה לא נחוץ: אם רק אלבום מעניין "
        "אתכם, דלגו ללשונית 3."
    ),
    "help_organize_1": "בוחרים אחת מהאפשרויות למטה.",
    "help_organize_2": "רואים איך התיקיות ייראו. עד כאן שום דבר לא זז.",
    "help_organize_3": "לוחצים על הכפתור הירוק. התחרטתם? יש כפתור שמחזיר הכול.",
    "help_album_t": "בונים את האלבום",
    "help_album_s": "כאן נולד האלבום",
    "help_album_d": "אומרים כמה גדול האלבום, רואים אילו תמונות נכנסות, והעמודים נבנים לבד.",
    "help_album_1": "שם וגודל: כמה עמודים וכמה תמונות בעמוד.",
    "help_album_2": "התמונות, יום אחרי יום. לחיצה על תמונה מוציאה או מכניסה אותה.",
    "help_album_3": "לוחצים על בנייה, ורואים את העמודים.",
    "help_studio_t": "נותנים לאלבום את הצורה הסופית",
    "help_studio_s": "השלב האחרון",
    "help_studio_d": "עוברים עמוד אחרי עמוד, מתקנים מה שלא מוצא חן, ושומרים קובץ PDF לבית הדפוס.",
    "help_studio_1": "מדפדפים בין העמודים. גוררים תמונה כדי לשנות את הסדר.",
    "help_studio_2": "לוחצים על תמונה במקום שחייב להישאר בפנים, וכותבים כיתוב.",
    "help_studio_3": "למטה לוחצים על שמירת PDF. הקובץ נשמר בתיקיית התמונות.",
    "hint_cull": "**עכשיו:** עברו על התמונות למטה. סיימתם? ממשיכים לאלבום.",
    "hint_cull_none": (
        "**עכשיו:** עוד לא נשארה אף תמונה. החזירו כמה תמונות, או בחרו להחמיר פחות בסרגל הצד."
    ),
    "hint_organize": "**עכשיו:** בחרו מה לעשות עם הקבצים, או דלגו. הלשונית הזאת לא חובה.",
    "hint_name": "**עכשיו:** כתבו שם לאלבום.",
    "hint_plan": "**עכשיו:** בחרו כמה עמודים וכמה תמונות בעמוד, ולחצו על ״שמירת התכנון״.",
    "hint_fit": "**עכשיו:** בחלק ב׳ מחליטים אילו תמונות נכנסות, עד שהמספר מתאים לגודל האלבום.",
    "hint_album": "**עכשיו:** הכול מוכן. בחלק ג׳ לוחצים על הבנייה.",
    "hint_built": "**האלבום בנוי.** העמודים למטה. ממשיכים לעריכה ולשמירה.",
    "hint_no_album": "**עוד אין אלבום לערוך.** קודם בונים אותו.",
    "hint_export": "**עכשיו:** עברו על העמודים, ובסוף שמרו PDF למטה.",
    "hint_done": "**הקובץ נשמר.** אפשר עדיין לשנות הכול ולשמור שוב.",
    "hint_guide": "כאן כל ההסברים במקום אחד. הכפתור בכל כרטיס לוקח ישר לשלב.",
    "hint_to_album": "לאלבום",
    "hint_to_studio": "לעריכה ולשמירה",
    "day_in": "{n} באלבום, מתוך {total}",
    "day_all": "לראות את כל {n} התמונות של היום, גם אלה שבחוץ",
    "day_less": "להראות פחות",
    "pick_add": "לחיצה מכניסה לאלבום",
    "pick_drop": "לחיצה מוציאה מהאלבום",
    "pages_title": "העמודים שנבנו",
    "page_edit": "עמוד {n} · לערוך",
    "pages_more": "עוד {n} עמודים",
    "hint_album_none": "**עוד לא נשארה אף תמונה,** אז אין ממה לבנות. קודם בוחרים תמונות.",
    "hint_to_photos": "לתמונות",
}

STRINGS: dict[str, dict[str, str]] = {"en": EN, "he": HE}


def translate(language: str, key: str, **values: object) -> str:
    """Return the text for ``key`` in ``language``, formatted with ``values``."""
    table = STRINGS.get(language, STRINGS[DEFAULT_LANGUAGE])
    text = table[key]
    return text.format(**values) if values else text
