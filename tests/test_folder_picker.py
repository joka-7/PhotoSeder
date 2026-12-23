"""The folder picker must carry Hebrew folder names across the process boundary."""

from __future__ import annotations

import io
import subprocess
import sys

import pytest

from photoseder import launcher
from photoseder.services import folder_picker

HEBREW_PATH = r"C:\Users\ג'ונתן\תמונות"


def test_child_writes_utf8_even_when_the_console_is_cp1252(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: a Windows-style pipe whose text layer cannot encode Hebrew.
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(folder_picker, "show_dialog", lambda title: HEBREW_PATH)

    # Act
    code = launcher.main(["--pick-folder", "title"])

    # Assert
    assert code == 0
    assert raw.getvalue().decode("utf-8").strip() == HEBREW_PATH


def test_parent_reads_the_path_as_utf8(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    def fake_run(*args: object, **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess([], 0, stdout=f"{HEBREW_PATH}\n".encode(), stderr=b"")

    monkeypatch.setattr(folder_picker.subprocess, "run", fake_run)

    # Act / Assert
    assert folder_picker.pick_folder("title") == HEBREW_PATH


def test_cancelled_dialog_gives_none(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    monkeypatch.setattr(
        folder_picker.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess([], 0, stdout=b"\n", stderr=b""),
    )

    # Act / Assert
    assert folder_picker.pick_folder() is None
