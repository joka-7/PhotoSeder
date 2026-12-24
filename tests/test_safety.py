"""Nothing the user has may get lost: files, photo information, decisions."""

from __future__ import annotations

import json
import os
import struct
import zlib
from pathlib import Path

import piexif
import pytest
from PIL import Image

from photoseder.domain.enums import FileActionMode, OrganizationStrategy, RejectionCategory
from photoseder.orchestrator import pipeline as pipeline_module
from photoseder.orchestrator.pipeline import Pipeline
from photoseder.services.interfaces import ExportOptions, MetadataStatus
from photoseder.services.metadata_writer import ExifMetadataWriter
from photoseder.services.organizer import FolderOrganizer
from photoseder.services.state_manager import JsonStateStore

JOURNAL = ".photoseder_journal.json"


def _files(root: Path) -> set[str]:
    return {
        p.relative_to(root).as_posix()
        for p in root.rglob("*")
        if p.is_file() and not any(part.startswith(".") for part in p.relative_to(root).parts)
    }


# ------------------------------------------------------------------- journal


@pytest.mark.parametrize("mode", list(FileActionMode))
def test_crash_in_the_middle_of_a_batch_can_be_undone(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch, mode: FileActionMode
) -> None:
    # Arrange: the program dies while the seventh file is handled.
    root, before = pipeline.root, _files(pipeline.root)
    real, calls = FolderOrganizer._execute, []

    def dying(self, transaction, batch) -> None:
        if len(calls) == 6:
            # A dead process runs no clean-up code either.
            monkeypatch.setattr(FolderOrganizer, "_write_journal", lambda *a: None)
            raise KeyboardInterrupt
        calls.append(1)
        real(self, transaction, batch)

    with monkeypatch.context() as patch:
        patch.setattr(FolderOrganizer, "_execute", dying)
        with pytest.raises(KeyboardInterrupt):
            pipeline.execute_organization(OrganizationStrategy.BY_DAY, mode)
    monkeypatch.undo()
    assert _files(root) != before

    # Act
    reopened = Pipeline(root)
    reopened.scan_and_analyze()
    reopened.undo_last_organization()

    # Assert
    assert _files(root) == before
    assert not reopened.can_undo_organization()


def test_scan_follows_files_moved_before_a_crash(pipeline: Pipeline) -> None:
    # Arrange: one photo was moved, but neither journal nor state know about it.
    pipeline.set_selected(next(iter(pipeline.state.photos)), False)
    batch = pipeline.preview_organization(OrganizationStrategy.BY_DAY, FileActionMode.MOVE)
    organizer = FolderOrganizer(pipeline.root)
    full = organizer.organize(
        list(pipeline.state.photos.values()), [], OrganizationStrategy.BY_DAY, FileActionMode.MOVE
    )
    for transaction in full.transactions:
        transaction.executed = False
    organizer._write_journal([full])

    # Act
    reopened = Pipeline(pipeline.root)
    report = reopened.scan_and_analyze()

    # Assert
    assert len(batch) == len(full.transactions)
    assert report.analyzed == 0 and report.removed == 0


def _journal(root: Path, source: str, destination: str, mode: str = "move", dirs=()) -> None:
    transaction = {
        "photo_id": "x",
        "source": source,
        "destination": destination,
        "mode": mode,
        "executed": True,
    }
    if mode != "move" and Path(destination).exists():
        stat = Path(destination).stat()
        transaction |= {"dest_inode": stat.st_ino, "dest_size": stat.st_size}
    batch = {
        "batch_id": "b",
        "created_at": "2026-01-01T00:00:00",
        "strategy": "by_day",
        "mode": mode,
        "transactions": [transaction],
        "created_dirs": list(dirs),
    }
    (root / JOURNAL).write_text(json.dumps({"batches": [batch]}), encoding="utf-8")


def test_a_foreign_journal_cannot_touch_files_outside_the_folder(tmp_path: Path) -> None:
    # Arrange
    root, outside = tmp_path / "album", tmp_path / "private"
    root.mkdir()
    outside.mkdir()
    (tmp_path / "empty").mkdir()
    secret = outside / "secret.txt"
    secret.write_text("mine")
    (root / "link").symlink_to(outside, target_is_directory=True)
    attacks = [
        (str(root / "a.txt"), str(secret), "move"),
        ("a.txt", "../private/secret.txt", "move"),
        ("a.txt", "link/secret.txt", "move"),
        ("a.txt", "sub/../../private/secret.txt", "move"),
        ("a.txt", str(secret), "copy"),
    ]

    for source, destination, mode in attacks:
        # Act
        _journal(root, source, destination, mode, dirs=[str(tmp_path / "empty")])
        organizer = FolderOrganizer(root)
        assert not organizer.can_undo()
        organizer.undo_last_operation()

        # Assert
        assert secret.read_text() == "mine", destination
        assert (tmp_path / "empty").is_dir()
        assert not (root / "a.txt").exists()


def test_a_foreign_journal_cannot_move_files_out(tmp_path: Path) -> None:
    root = tmp_path / "album"
    root.mkdir()
    (root / "evil.sh").write_text("x")
    _journal(root, "../evil.sh", "evil.sh")

    FolderOrganizer(root).undo_last_operation()

    assert (root / "evil.sh").exists() and not (tmp_path / "evil.sh").exists()


def test_corrupt_journal_is_kept_aside(pipeline: Pipeline) -> None:
    journal = pipeline.root / JOURNAL
    journal.write_text("{broken", encoding="utf-8")

    pipeline.execute_organization(OrganizationStrategy.BY_DAY, FileActionMode.MOVE)

    assert (pipeline.root / f"{JOURNAL}.corrupt").read_text(encoding="utf-8") == "{broken"
    assert pipeline.can_undo_organization()


def test_state_with_paths_outside_the_folder_is_cleaned(pipeline: Pipeline) -> None:
    # Arrange
    path = JsonStateStore().state_path(pipeline.root)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["photos"][0]["rel_path"] = "../../secret.jpg"
    data["photos"][1]["photo_id"] = "../../../target"
    data["photos"][2]["rel_path"] = "C:/Windows/x.jpg"
    path.write_text(json.dumps(data), encoding="utf-8")

    # Act
    loaded = JsonStateStore().load(pipeline.root)

    # Assert
    assert loaded is not None and len(loaded.photos) == len(data["photos"]) - 3


# ------------------------------------------------------------------ renaming


def _by_name(pipe: Pipeline) -> dict[str, str]:
    return {pid: photo.name for pid, photo in pipe.state.photos.items()}


def test_renumbering_from_another_number_gives_clean_names(pipeline: Pipeline) -> None:
    # Arrange
    pipeline.rename_photos(pipeline.numbered_names("Trip", only_kept=False))
    first = _by_name(pipeline)
    names = pipeline.numbered_names("Trip", only_kept=False, start=2)

    # Act
    batch = pipeline.rename_photos(names)

    # Assert
    assert batch.executed_count == len(batch.transactions)
    assert _by_name(pipeline) == {pid: f"{name}.jpg" for pid, name in names.items()}
    assert all(p.absolute_path(pipeline.root).is_file() for p in pipeline.state.photos.values())
    pipeline.undo_last_organization()
    assert _by_name(pipeline) == first


def test_two_photos_can_swap_names(pipeline: Pipeline) -> None:
    # Arrange
    a, b = [p for p in pipeline.state.photos.values()][:2]
    before = _by_name(pipeline)
    content = {p.photo_id: p.absolute_path(pipeline.root).read_bytes() for p in (a, b)}

    # Act
    pipeline.rename_photos({a.photo_id: Path(b.name).stem, b.photo_id: Path(a.name).stem})

    # Assert
    after = _by_name(pipeline)
    assert after[a.photo_id] == before[b.photo_id] and after[b.photo_id] == before[a.photo_id]
    for photo in (a, b):
        assert photo.absolute_path(pipeline.root).read_bytes() == content[photo.photo_id]
    pipeline.undo_last_organization()
    assert _by_name(pipeline) == before
    for photo in (a, b):
        assert photo.absolute_path(pipeline.root).read_bytes() == content[photo.photo_id]


# ---------------------------------------------------------------------- EXIF


def _any_photo(pipe: Pipeline):
    return next(iter(pipe.state.photos.values()))


def test_damaged_exif_is_left_alone(pipeline: Pipeline) -> None:
    # Arrange: the GPS block points far beyond the end of the data.
    photo = _any_photo(pipeline)
    path = photo.absolute_path(pipeline.root)
    good = piexif.dump({"0th": {piexif.ImageIFD.Make: b"Canon"}, "GPS": {1: b"N"}})
    pointer = good.index(struct.pack(">HHI", 0x8825, 4, 1)) + 8
    bad = good[:pointer] + struct.pack(">I", 60_000) + good[pointer + 4 :]
    Image.new("RGB", (80, 60)).save(path, exif=bad)
    original = path.read_bytes()

    # Act
    result = ExifMetadataWriter().write(path, photo, None)

    # Assert
    assert result.status is MetadataStatus.FAILED
    assert path.read_bytes() == original


def test_exif_written_with_a_number_where_bytes_belong_keeps_everything(
    pipeline: Pipeline,
) -> None:
    # Arrange: SceneType as a plain number makes piexif.dump fail.
    photo = _any_photo(pipeline)
    path = photo.absolute_path(pipeline.root)
    exif = {
        "0th": {piexif.ImageIFD.Make: b"Canon"},
        "Exif": {
            piexif.ExifIFD.DateTimeOriginal: b"2020:01:02 03:04:05",
            piexif.ExifIFD.MakerNote: b"camera secrets",
            piexif.ExifIFD.SceneType: b"\x01",
        },
    }
    Image.new("RGB", (80, 60)).save(path, exif=piexif.dump(exif))
    raw = path.read_bytes()
    entry = struct.pack(">HHI", piexif.ExifIFD.SceneType, 7, 1)
    assert raw.count(entry) == 1
    path.write_bytes(raw.replace(entry, struct.pack(">HHI", piexif.ExifIFD.SceneType, 1, 1)))

    # Act
    result = ExifMetadataWriter().write(path, photo, None)

    # Assert
    assert result.status is MetadataStatus.WRITTEN, result.message
    after = piexif.load(str(path))
    assert after["0th"][piexif.ImageIFD.Make] == b"Canon"
    assert after["Exif"][piexif.ExifIFD.DateTimeOriginal] == b"2020:01:02 03:04:05"
    assert after["Exif"][piexif.ExifIFD.MakerNote] == b"camera secrets"


def test_old_hebrew_caption_survives_byte_for_byte(pipeline: Pipeline) -> None:
    # Arrange
    photo = _any_photo(pipeline)
    path = photo.absolute_path(pipeline.root)
    caption = "סבתא בחוף".encode("cp1255")
    Image.new("RGB", (80, 60)).save(
        path, exif=piexif.dump({"0th": {piexif.ImageIFD.ImageDescription: caption}})
    )

    # Act: twice, so the summary of the first run is replaced, not repeated.
    for _ in range(2):
        assert ExifMetadataWriter().write(path, photo, None).status is MetadataStatus.WRITTEN

    # Assert
    description = piexif.load(str(path))["0th"][piexif.ImageIFD.ImageDescription]
    assert description.endswith(caption) and description.count(b"]") <= 1


# ---------------------------------------------------------------------- scan


def _png_header(width: int, height: int) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(b"0"))


def test_one_bad_file_does_not_stop_the_scan(
    library: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange: a decompression bomb, and a file whose reading fails unexpectedly.
    (library / "bomb.png").write_bytes(_png_header(40_000, 40_000))
    pipe = Pipeline(library)
    real = pipe._analyzer.analyze

    def analyze(root: Path, rel_path: str):
        if rel_path == "a_sharp.jpg":
            raise struct.error("strange file")
        return real(root, rel_path)

    monkeypatch.setattr(pipe._analyzer, "analyze", analyze)

    # Act
    report = pipe.scan_and_analyze()

    # Assert
    assert set(report.errors) == {"bomb.png", "a_sharp.jpg"}
    assert len(pipe.state.photos) == 13


def test_failed_save_keeps_the_decision_and_reports(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    photo = _any_photo(pipeline)
    wanted = not photo.is_selected

    def full_disk(*_args) -> None:
        raise OSError("disk full")

    # Act
    with monkeypatch.context() as patch:
        patch.setattr(pipeline._state_store, "save", full_disk)
        pipeline.set_selected(photo.photo_id, wanted)

    # Assert
    assert pipeline.save_error == "disk full" and photo.is_selected is wanted
    pipeline.set_rating(photo.photo_id, 3)
    assert pipeline.save_error == ""
    assert Pipeline(pipeline.root).state.photos[photo.photo_id].is_selected is wanted


# -------------------------------------------------------------------- export


def test_exported_album_is_not_scanned_as_new_photos(pipeline: Pipeline) -> None:
    # Arrange
    pipeline.generate_album()
    folder = pipeline.export_portable(ExportOptions()).parent
    count = len(pipeline.state.photos)

    # Act / Assert: also for an album exported before the marker existed.
    assert pipeline.scan_and_analyze().analyzed == 0
    (folder / ".photoseder_export").unlink()
    assert pipeline.scan_and_analyze().analyzed == 0
    assert len(pipeline.state.photos) == count


def test_removed_photo_does_not_stay_in_the_portable_folder(pipeline: Pipeline) -> None:
    # Arrange
    pipeline.generate_album()
    images = pipeline.export_portable(ExportOptions()).parent / "images"
    (images / "my own.jpg").write_bytes(b"keep me")
    victim = pipeline.keepers()[0]
    assert any(victim.name.split(".")[0] in p.name for p in images.iterdir())

    # Act
    pipeline.set_selected(victim.photo_id, False)
    pipeline.export_portable(ExportOptions())

    # Assert
    assert not any(victim.name.split(".")[0] in p.name for p in images.iterdir())
    assert (images / "my own.jpg").exists()
    assert len(list(images.iterdir())) == len(pipeline.keepers()) + 1


def test_export_into_a_users_folder_deletes_nothing(pipeline: Pipeline, tmp_path: Path) -> None:
    pipeline.generate_album()
    mine = tmp_path / "mine" / "images" / "001_holiday.jpg"
    mine.parent.mkdir(parents=True)
    mine.write_bytes(b"mine")

    pipeline.export_portable(ExportOptions(), tmp_path / "mine")

    assert mine.read_bytes() == b"mine"


def test_export_replaces_only_its_own_file(pipeline: Pipeline) -> None:
    # Arrange
    pipeline.generate_album()
    target = pipeline.root / "trip.html"
    target.write_text("<p>my own page</p>", encoding="utf-8")

    # Act
    first = pipeline.export_album(ExportOptions(), target)
    second = pipeline.export_album(ExportOptions(), target)

    # Assert
    assert target.read_text(encoding="utf-8") == "<p>my own page</p>"
    assert first == second == pipeline.root / "trip_1.html"


def test_missing_album_photos_are_listed(pipeline: Pipeline) -> None:
    pipeline.generate_album()
    assert pipeline.missing_album_files() == []
    victim = pipeline.keepers()[0]

    os.remove(victim.absolute_path(pipeline.root))

    assert pipeline.missing_album_files() == [victim.rel_path]


# ------------------------------------------------------------------ decisions


def test_second_window_does_not_overwrite_the_first(pipeline: Pipeline) -> None:
    # Arrange
    other = Pipeline(pipeline.root)
    a, b = [p.photo_id for p in pipeline.keepers()[:2]]

    # Act
    pipeline.set_selected(a, False)
    other.set_selected(b, False)

    # Assert
    saved = Pipeline(pipeline.root).state.photos
    assert not saved[a].is_selected and not saved[b].is_selected
    assert pipeline.refresh() and not pipeline.state.photos[b].is_selected
    assert not pipeline.refresh()


def test_decisions_travel_between_main_folder_and_day_folder(pipeline: Pipeline) -> None:
    # Arrange
    pipeline.execute_organization(OrganizationStrategy.BY_DAY, FileActionMode.MOVE)
    day = Pipeline(pipeline.root / "2026-10-16")
    day.scan_and_analyze()
    photo = day.keepers()[0]

    # Act: reject in the day folder, look from the main folder.
    day.set_selected(photo.photo_id, False)
    day.set_caption(photo.photo_id, "סבא")
    report = pipeline.scan_and_analyze()

    # Assert
    above = next(p for p in pipeline.state.photos.values() if p.name == photo.name)
    assert report.synced == 1
    assert above.rejection_category is RejectionCategory.MANUAL and above.caption == "סבא"

    # Act: change the mind in the main folder; the later decision wins below too.
    pipeline.set_selected(above.photo_id, True)
    day.scan_and_analyze()

    # Assert
    assert day.state.photos[photo.photo_id].is_selected


def test_new_day_folder_starts_with_the_main_folders_settings(pipeline: Pipeline) -> None:
    import dataclasses

    pipeline.execute_organization(OrganizationStrategy.BY_DAY, FileActionMode.MOVE)
    pipeline.update_config(dataclasses.replace(pipeline.state.config, blur_threshold=50.0))

    assert Pipeline(pipeline.root / "2026-10-16").state.config.blur_threshold == 50.0


def test_decisions_and_page_edits_can_be_undone_step_by_step(pipeline: Pipeline) -> None:
    # Arrange
    pipeline.generate_album()
    pages = [page.to_dict() for page in pipeline.state.pages]
    photo = pipeline.keepers()[0]

    # Act
    pipeline.delete_page(pipeline.state.pages[0].page_id)
    pipeline.set_selected(photo.photo_id, False)
    pipeline.generate_album()

    # Assert
    assert pipeline.undo_edit() and not pipeline.state.photos[photo.photo_id].is_selected
    assert pipeline.undo_edit() and pipeline.state.photos[photo.photo_id].is_selected
    assert not pipeline.state.photos[photo.photo_id].selection_locked
    assert pipeline.undo_edit()
    assert [page.to_dict() for page in pipeline.state.pages] == pages
    assert pipeline.undo_edit() and not pipeline.state.pages
    assert not pipeline.undo_edit() and not pipeline.can_undo_edit()


def test_many_decisions_are_saved_once(pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    saves: list[int] = []
    real = pipeline._state_store.save
    monkeypatch.setattr(pipeline._state_store, "save", lambda state: (saves.append(1), real(state)))
    quotas = {u.key: 0 for u in pipeline.unit_overview(pipeline_module.GroupBy.DAY)}

    # Act
    changed = pipeline.apply_quotas(quotas, pipeline_module.GroupBy.DAY)

    # Assert
    assert len(changed) > 3 and len(saves) == 1
    pipeline.undo_edit()
    assert pipeline.keepers()
