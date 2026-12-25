# PhotoSeder

<img src="photoseder/ui/logo.png" width="96" alt="PhotoSeder logo">

A **100% local-first** photo curation, folder organizer, EXIF tagger and photo album engine with a
Streamlit UI. Every analysis step runs on your machine with OpenCV, Pillow and piexif. No image,
path or piece of metadata is sent anywhere; Streamlit telemetry is disabled in
`.streamlit/config.toml` and the exported album references no remote assets.

## Run it

Requires Python 3.12 or newer.

```bash
python -m venv .venv
```

```bash
source .venv/bin/activate
```

On Windows use `.venv\Scripts\activate` instead.

```bash
pip install -e .
```

`-e .` installs PhotoSeder and all its dependencies (it replaces `pip install -r requirements.txt`),
which also makes the tests importable.

```bash
streamlit run photoseder/ui/app.py
```

Run the last command from the repository root so `.streamlit/config.toml` is picked up (the
`photoseder` command below works from anywhere). The app
opens at `http://localhost:8501`. Paste a folder path in the sidebar and press **Open & scan**.

### Open it like a desktop program

After `pip install -e .` you can start PhotoSeder in its own window (no address bar) with:

```bash
photoseder
```

On Windows you can also double-click `PhotoSeder.bat` in the repository folder, or make a shortcut
to it on the desktop. It uses Edge or Chrome, which Windows already has, and stops the local
server when you close the window.

### Windows installer (no Python needed)

`.github/workflows/desktop.yml` builds a Windows program with PyInstaller and wraps it in an
installer. Each run uploads `PhotoSeder-Setup-*.exe` and a portable zip as artifacts of the run;
pushing a `v*` tag publishes them as a release. The installer needs no administrator rights and
adds a Start-menu entry and an optional desktop shortcut.

HEIC/HEIF (iPhone) photos are supported out of the box.

The Windows build installs exact, hash-checked versions from `packaging/requirements-windows.txt`;
the command that regenerates it is at the top of that file. The installer is not code-signed, so
Windows SmartScreen warns before running it.

Run the tests with:

```bash
pytest
```

## What it does

The screen is either fully **Hebrew (right to left)** or fully **English**; pick it at the top of the
sidebar. Every setting has a help tooltip, and the **Guide** tab explains everything on screen.

| Tab | Function |
|---|---|
| 1 · Choose photos | Statistics, filterable gallery, restore/reject, **one-by-one review** with keys (1 keep, 2 reject, 3 undo, arrows), lenient/normal/strict presets, step-by-step undo |
| 2 · Tidy files (optional) | Split into days, set rejects aside, give names, or sort by event, type or album page; shows the photos of every folder first, reports progress, can be stopped, finished later and undone; write ratings and keywords to EXIF or `.xmp` |
| 3 · The album | Name and size the album, see its photos day by day and click them in or out (pinned photos are never dropped), then build everything or one event at a time |
| 4 · Edit and save | Drag photos into order, click a photo where the crop must stay, captions, cover photo, layouts; export **PDF**, a portable folder or a single HTML file |

**Repeated photos.** Near-identical shots are grouped and only the best one is kept. By default only
photos taken within the *burst window* are compared; *Find look-alikes even when taken far apart*
compares every photo with every other.

**Print size.** From the pixel count, each photo gets the largest standard print that stays sharp
(10x15, 13x18, A5, A4, A3, 50x70 at 150 DPI minimum) and a 0-1 *print score*. A photo with too low a
score never gets a full album page.

**PDF.** Printed by the Edge or Chrome already on the computer, one sheet per album page, with an
optional 3 mm bleed. Sizes: A4 landscape or portrait, and 20, 21 or 30 cm square. Without such a
browser, export the single HTML file and print it to PDF yourself.

**Guide.** The *Guide* tab shows the six steps to an album with your own numbers and a button to each
place, and answers questions you can search. A short tour opens the first time the program starts.

**Dates.** Taken from EXIF, else from Google Takeout's `.json` file next to the photo, else from a
date in the file name (WhatsApp, phone cameras, screenshots), else from the file time.

**Main folder and day folders.** Decisions made in one show up in the other at the next scan; for
each photo the latest decision wins.

## Architecture

```text
photoseder/
├── domain/          enums.py, models.py        pure data, no third-party imports
├── services/
│   ├── interfaces.py        Protocols for every service
│   ├── analyzer.py          sharpness, exposure, faces/eyes, scene, score, stars
│   ├── deduplicator.py      dHash, burst culling, event clustering
│   ├── organizer.py         planned/dry-run file operations + undo journal
│   ├── metadata_writer.py   lossless EXIF rating and keyword injection
│   ├── layout_planner.py    page template selection
│   ├── state_manager.py     JSON cache + incremental change detection
│   ├── thumbnails.py        on-disk thumbnail cache for the UI
│   └── exporter.py          HTML5 / CSS Grid album renderer
├── orchestrator/pipeline.py  the single entry point used by the UI
└── ui/app.py                 Streamlit application
```

The pipeline receives its services by constructor injection and depends only on the protocols, so
any service can be swapped (for example a different `FaceDetector`) without touching the UI.

### Scoring

| Component | Weight | Measurement |
|---|---|---|
| Sharpness | 55% | 90th-percentile tile variance of the Laplacian on a 1024 px copy, `min(1, var / (3 × blur threshold))` |
| Exposure / contrast | 25% | Histogram clipping (≤5, ≥250), RMS contrast, mean luminance |
| Resolution | 10% | `min(1, megapixels / 8)` |
| Eyes open | 10% | Mean of `min(eyes found, 2) / 2` over detected faces |

Stars: ≥0.85 → 5, ≥0.70 → 4, ≥0.55 → 3, ≥0.40 → 2, otherwise 1 (rejected).

### Deliberate deviations from the original specification

- **Quality gates.** With the specified weights alone, a completely blurred but well-exposed photo
  still scores about 0.43 and would be kept. A photo below the blur threshold, or below the
  exposure gate, is therefore capped just under the reject threshold and rejected with a specific reason.
- **No faces → weights renormalized.** Without this, a faceless photo could never exceed 0.90.
- **Tiled sharpness** instead of one whole-frame variance, so a sharp subject on a blurred
  background is not flagged as blurry.
- **Hero pages** use the configurable hero threshold (default 0.82) rather than "5 stars", since
  the two numbers in the specification conflict.
- **One event naming scheme**, `YYYY-MM-DD_Morning|Afternoon|Evening|Night` (with `_2`, `_3` on
  collision), for both chapter titles and event folders.
- **OpenCV is pinned to 4.x.** OpenCV 5 removed the Haar cascade detector the specification requires.

## Files PhotoSeder creates in your photo folder

| File | Purpose |
|---|---|
| `.photoseder_state.json` | Cached analysis, your manual decisions and the album |
| `.photoseder_journal.json` | Undo journal; exists only while there is something to undo |
| `.photoseder_cache/` | Thumbnails; safe to delete |
| `PhotoSeder_Album.pdf` / `.html` | Exported album (name is configurable); a file PhotoSeder did not write is never replaced |
| `PhotoSeder_Album_Portable/` | Exported album folder; skipped when scanning |

## Known limitations

- **Blink detection is approximate.** The Haar eye cascade reports whether eyes were *found*, which
  correlates with open eyes but is unreliable with glasses, profiles and small faces. Haar face
  detection also produces occasional false positives.
- **Ratings are written to EXIF only** (`Rating`, `RatingPercent`, `XPKeywords`,
  `ImageDescription`), which Windows Explorer and many viewers read. Choose **Sidecar .xmp files**
  (or **Both**) in tab 2 to also write standard `.xmp` sidecars (`xmp:Rating`, `dc:subject`) that
  Lightroom, Bridge and digiKam read; they work for every format and leave the images untouched.
- **Videos and RAW files** are moved only when **Include videos, RAW files and .xmp sidecars** is
  ticked in tab 2: same-name files follow their photo (and its new name); with *by day* / *by
  event*, other videos are filed by their timestamp (within 30 minutes of a keeper for events).
- **EXIF tagging works for JPEG only** and cannot be undone; other formats are skipped and counted.
  A file whose EXIF cannot be rewritten without losing something is left as it is and reported.
- **No people recognition.** Photos cannot be grouped by who is in them.
- **Tag before hard-linking.** Tagging replaces the file atomically, which gives it a new identity
  on disk; hard links created earlier keep pointing at the untagged version.
- **Events are split by time gap only** (default 3 hours, adjustable), so a party that runs past
  midnight stays one chapter; each is named by its start, e.g. `2026-06-05_Evening`.
- The default thresholds were calibrated on a small set of sample images; expect to adjust
  *Blur sensitivity* for your camera.
