"""Dates of photos without EXIF: Google Takeout, then file name, then file time."""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import pytest

from photoseder.domain.enums import FileActionMode, OrganizationStrategy
from photoseder.orchestrator.pipeline import Pipeline
from photoseder.services.capture_dates import (
    date_from_name,
    date_from_takeout,
    find_takeout_sidecar,
)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("IMG-20230704-WA0001.jpg", datetime(2023, 7, 4, 12, 0, 1)),
        ("IMG_20230704_183012.jpg", datetime(2023, 7, 4, 18, 30, 12)),
        ("20230704_183012(0).jpg", datetime(2023, 7, 4, 18, 30, 12)),
        ("PXL_20230704_183012345.jpg", datetime(2023, 7, 4, 18, 30, 12)),
        ("Screenshot_2023-07-04-18-30-12-55_ab.png", datetime(2023, 7, 4, 18, 30, 12)),
        ("WhatsApp Image 2023-07-04 at 18.30.12.jpeg", datetime(2023, 7, 4, 18, 30, 12)),
        ("2026-10-15_09-30-12_1.jpg", datetime(2026, 10, 15, 9, 30, 12)),
        ("2023-07-04.jpg", datetime(2023, 7, 4, 12)),
        ("IMG_1234.jpg", None),
        ("DSC20231399.jpg", None),
        ("1234567890123.jpg", None),
        ("photo 1080x1920.jpg", None),
        ("18501231.jpg", None),
        ("99992023070412.jpg", None),
    ],
)
def test_date_from_name(name: str, expected: datetime | None) -> None:
    assert date_from_name(name) == expected


@pytest.mark.parametrize(
    ("photo", "sidecar"),
    [
        ("IMG_1.jpg", "IMG_1.jpg.json"),
        ("IMG_1.jpg", "IMG_1.jpg.supplemental-metadata.json"),
        ("IMG_1.jpg", "IMG_1.jpg.suppl.json"),
        ("IMG_1(2).jpg", "IMG_1.jpg(2).json"),
        ("IMG_1(2).jpg", "IMG_1.jpg.supplemental-metadata(2).json"),
        ("IMG_1-edited.jpg", "IMG_1.jpg.json"),
        ("a" * 50 + ".jpg", "a" * 46 + ".json"),
    ],
)
def test_takeout_sidecar_names(tmp_path: Path, photo: str, sidecar: str) -> None:
    (tmp_path / sidecar).write_text(
        json.dumps({"photoTakenTime": {"timestamp": "1500000000"}}), encoding="utf-8"
    )
    (tmp_path / "IMG_11.jpg.json").write_text("{}")

    assert find_takeout_sidecar(tmp_path / photo) == tmp_path / sidecar
    assert date_from_takeout(tmp_path / photo) == datetime.fromtimestamp(1_500_000_000)


def test_takeout_date_survives_sorting_into_day_folders(tmp_path: Path, make_photo) -> None:
    # Arrange: no EXIF date, a date only in the sidecar, and a recent file time.
    for index in range(2):
        path = make_photo(f"lib/IMG_{index}.jpg", seed=index)
        path.with_name(path.name + ".json").write_text(
            json.dumps({"photoTakenTime": {"timestamp": str(1_500_000_000 + index)}})
        )
        os.utime(path, (1_700_000_000, 1_700_000_000))
    pipe = Pipeline(tmp_path / "lib")
    pipe.scan_and_analyze()
    taken = datetime.fromtimestamp(1_500_000_000)

    # Act
    pipe.execute_organization(OrganizationStrategy.BY_DAY, FileActionMode.MOVE)
    day = Pipeline(tmp_path / "lib" / f"{taken:%Y-%m-%d}")
    day.scan_and_analyze()

    # Assert
    assert min(p.captured_at for p in day.state.photos.values()) == taken


def test_broken_sidecar_is_ignored(tmp_path: Path) -> None:
    (tmp_path / "a.jpg.json").write_text("[1")
    assert date_from_takeout(tmp_path / "a.jpg") is None
