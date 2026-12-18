"""Locating, and on request fetching, the YuNet face-detection model.

The app never downloads anything by itself. To switch to the better detector run

    python -m photoseder.services.face_models

once; it fetches the 230 KB file from the OpenCV model zoo, checks its SHA-256
and stores it in the per-user data folder. The file can also be copied by hand
to any of the places listed by :func:`model_search_paths`.
"""

from __future__ import annotations

import hashlib
import os
import sys
import urllib.request
from pathlib import Path

MODEL_NAME = "face_detection_yunet_2023mar.onnx"
MODEL_SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
MODEL_SIZE = 232589
MODEL_URL = (
    "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/"
    "face_detection_yunet/" + MODEL_NAME
)
ENV_VARIABLE = "PHOTOSEDER_YUNET_MODEL"


def user_model_dir() -> Path:
    """Per-user folder for downloaded models."""
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME")
    root = Path(base) if base else Path.home() / ".local" / "share"
    return root / "PhotoSeder" / "models"


def model_search_paths() -> list[Path]:
    """Places the model file is looked for, first match wins."""
    paths: list[Path] = []
    override = os.environ.get(ENV_VARIABLE)
    if override:
        paths.append(Path(override))
    paths.append(user_model_dir() / MODEL_NAME)
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        paths.append(Path(bundle) / "models" / MODEL_NAME)
    paths.append(Path(__file__).resolve().parent.parent / "models" / MODEL_NAME)
    return paths


def is_valid_model(path: Path) -> bool:
    """Whether ``path`` is the expected model file (size and SHA-256 match)."""
    try:
        if path.stat().st_size != MODEL_SIZE:
            return False
        return hashlib.sha256(path.read_bytes()).hexdigest() == MODEL_SHA256
    except OSError:
        return False


def find_model() -> Path | None:
    """The first valid model file found, or ``None`` (Haar cascades are used then)."""
    for path in model_search_paths():
        if path.is_file() and is_valid_model(path):
            return path
    return None


def download_model(destination: Path | None = None) -> Path:
    """Fetch the model once, verify it and store it.

    Args:
        destination: Target file; defaults to the per-user model folder.

    Returns:
        Path of the stored file.

    Raises:
        ValueError: The downloaded bytes are not the expected model.
    """
    target = destination or user_model_dir() / MODEL_NAME
    with urllib.request.urlopen(MODEL_URL, timeout=60) as response:  # noqa: S310 - fixed https URL
        data = response.read()
    if len(data) != MODEL_SIZE or hashlib.sha256(data).hexdigest() != MODEL_SHA256:
        raise ValueError("The downloaded file is not the expected YuNet model; nothing was saved.")
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_bytes(data)
    os.replace(temporary, target)
    return target


def main() -> int:
    """Command line entry: fetch the model unless it is already there."""
    existing = find_model()
    if existing is not None:
        print(f"YuNet model already available: {existing}")
        return 0
    print(f"Downloading {MODEL_NAME} ({MODEL_SIZE // 1024} KB) ...")
    try:
        path = download_model()
    except (OSError, ValueError) as exc:
        print(f"Could not fetch the model: {exc}", file=sys.stderr)
        return 1
    print(f"Saved and verified: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
