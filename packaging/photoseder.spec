# PyInstaller build for the Windows program.
#
#   pip install -e ".[desktop,build]" && pyinstaller packaging/photoseder.spec --noconfirm
#
# Produces dist/PhotoSeder/ (a folder: it starts faster and trips antivirus far
# less often than one self-extracting file). The installer wraps that folder.

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).resolve().parent

datas = [
    # The Streamlit script is run by path, so it ships as a file.
    (str(ROOT / "photoseder" / "ui" / "app.py"), "ui_script"),
    (str(ROOT / ".streamlit" / "config.toml"), ".streamlit"),
    (str(ROOT / "photoseder" / "ui" / "logo.png"), "photoseder/ui"),
]
binaries = []

# The YuNet face model, when the build machine has it (see the workflow step
# that fetches it); the program falls back to a simpler detector without it.
sys.path.insert(0, str(ROOT))
from photoseder.services.face_models import find_model  # noqa: E402

_model = find_model()
if _model is not None:
    datas.append((str(_model), "models"))
hiddenimports = collect_submodules("photoseder")

for package in ("streamlit", "cv2", "piexif", "jinja2", "altair", "pydeck", "pi_heif"):
    try:
        d, b, h = collect_all(package)
    except Exception:
        continue
    datas += d
    binaries += b
    hiddenimports += h
for package in ("streamlit", "pillow", "numpy"):
    datas += copy_metadata(package)

if sys.platform == "win32":
    hiddenimports += collect_submodules("webview")

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT)],
    datas=datas,
    binaries=binaries,
    hiddenimports=hiddenimports,
    excludes=["pytest", "ruff", "matplotlib"],
    noarchive=False,
)
pyz = PYZ(a.pure)

icon = ROOT / "packaging" / "photoseder.ico"

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PhotoSeder",
    console=False,
    icon=str(icon) if icon.is_file() else None,
)

coll = COLLECT(exe, a.binaries, a.datas, name="PhotoSeder")
