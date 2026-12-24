"""Changing thresholds re-evaluates from cached measurements, never from stale decisions."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from unittest.mock import patch

from photoseder.domain.models import ANALYSIS_VERSION, AnalysisConfig
from photoseder.orchestrator.pipeline import Pipeline
from photoseder.services.analyzer import OpenCvImageAnalyzer


def by_name(pipe: Pipeline) -> dict[str, object]:
    return {p.name: p for p in pipe.state.photos.values()}


def test_config_fingerprint_is_deterministic_and_sensitive() -> None:
    # Arrange
    base = AnalysisConfig()
    # Act / Assert
    assert base.fingerprint() == AnalysisConfig().fingerprint()
    assert base.fingerprint() != dataclasses.replace(base, blur_threshold=250.0).fingerprint()
    assert len(base.fingerprint()) == 64


def test_apply_config_rescoring_changes_decisions_without_reading_images(
    pipeline: Pipeline,
) -> None:
    # Arrange
    before = sum(p.is_selected for p in pipeline.state.photos.values())
    strict = dataclasses.replace(pipeline.state.config, reject_threshold=0.99)

    # Act
    with patch.object(OpenCvImageAnalyzer, "analyze", side_effect=AssertionError("pixels read")):
        report = pipeline.update_config(strict)

    # Assert
    after = sum(p.is_selected for p in pipeline.state.photos.values())
    assert report.changed and report.rescored == len(pipeline.state.photos)
    assert after < before
    assert report.newly_rejected == before - after
    assert pipeline.config_is_current


def test_same_config_is_a_no_op(pipeline: Pipeline) -> None:
    # Arrange
    same = dataclasses.replace(pipeline.state.config)
    # Act
    report = pipeline.update_config(same)
    # Assert
    assert not report.changed and report.rescored == 0


def test_loosening_after_tightening_matches_a_fresh_run(pipeline: Pipeline) -> None:
    # Arrange
    original = dataclasses.replace(pipeline.state.config)
    fresh = {p.name: (p.is_selected, p.rejection_category) for p in pipeline.state.photos.values()}
    # Act
    pipeline.update_config(dataclasses.replace(original, reject_threshold=0.99))
    pipeline.update_config(original)
    # Assert
    again = {p.name: (p.is_selected, p.rejection_category) for p in pipeline.state.photos.values()}
    assert again == fresh


def test_manual_decisions_survive_a_config_change(pipeline: Pipeline) -> None:
    # Arrange
    photos = by_name(pipeline)
    blurry = photos["b_blurry.jpg"]
    sharp = photos["a_sharp.jpg"]
    pipeline.set_selected(blurry.photo_id, True)  # user restores a rejected photo
    pipeline.set_selected(sharp.photo_id, False)  # user rejects a good one
    # Act
    pipeline.update_config(dataclasses.replace(pipeline.state.config, reject_threshold=0.30))
    pipeline.update_config(dataclasses.replace(pipeline.state.config, reject_threshold=0.99))
    # Assert
    assert blurry.is_selected and blurry.selection_locked
    assert not sharp.is_selected and sharp.selection_locked


def test_rescan_after_a_change_is_a_fast_rescore_and_reports_it(library: Path) -> None:
    # Arrange
    first = Pipeline(library)
    first.scan_and_analyze()
    first.update_config(dataclasses.replace(first.state.config, reject_threshold=0.65))

    # Act: reopen the folder, as the Rescan button does
    second = Pipeline(library)
    with patch.object(OpenCvImageAnalyzer, "analyze", side_effect=AssertionError("pixels read")):
        report = second.scan_and_analyze()

    # Assert
    assert not report.full_scan and report.rescored == len(second.state.photos)
    assert second.state.config.reject_threshold == 0.65
    assert second.config_is_current


def test_old_measurements_are_read_again_but_manual_choices_kept(library: Path) -> None:
    # Arrange
    first = Pipeline(library)
    first.scan_and_analyze()
    victim = by_name(first)["a_sharp.jpg"]
    first.set_selected(victim.photo_id, False)
    state_file = library / ".photoseder_state.json"
    data = json.loads(state_file.read_text(encoding="utf-8"))
    data["analysis_version"] = ANALYSIS_VERSION - 1
    state_file.write_text(json.dumps(data), encoding="utf-8")

    # Act
    second = Pipeline(library)
    report = second.scan_and_analyze()

    # Assert
    assert report.reanalyzed_all and report.analyzed == len(second.state.photos)
    kept = by_name(second)["a_sharp.jpg"]
    assert not kept.is_selected and kept.selection_locked
    assert second.state.analysis_version == ANALYSIS_VERSION


def test_state_without_version_fields_still_loads(library: Path) -> None:
    # Arrange: a state file written before the fields existed
    first = Pipeline(library)
    first.scan_and_analyze()
    state_file = library / ".photoseder_state.json"
    data = json.loads(state_file.read_text(encoding="utf-8"))
    data.pop("config_hash")
    data.pop("analysis_version")
    state_file.write_text(json.dumps(data), encoding="utf-8")
    # Act
    second = Pipeline(library)
    report = second.scan_and_analyze()
    # Assert
    # No version means version 1, whose capture dates are out of date.
    assert report.reanalyzed_all and not report.errors
    assert set(second.state.photos) == set(first.state.photos)


def test_a_different_face_detector_means_everything_is_measured_again(library: Path) -> None:
    # Arrange: a folder measured with the basic detector...
    first = Pipeline(library)
    first.scan_and_analyze()
    assert first.state.face_detector == first.face_detector_name

    # Act: ...reopened on a machine that now has another detector
    second = Pipeline(library)
    second.state.face_detector = "SomethingElse"
    report = second.scan_and_analyze()

    # Assert
    assert report.reanalyzed_all and report.analyzed == len(second.state.photos)
    assert second.state.face_detector == second.face_detector_name


def test_scan_from_scratch_reads_everything_and_keeps_manual_choices(
    pipeline: Pipeline,
) -> None:
    # Arrange: a manual decision and the number of photos.
    total = len(pipeline.state.photos)
    victim = pipeline.keepers()[0]
    pipeline.set_selected(victim.photo_id, False)

    # Act
    quick = pipeline.scan_and_analyze()
    scratch = pipeline.scan_and_analyze(from_scratch=True)

    # Assert
    assert quick.analyzed == 0 and not quick.forced
    assert scratch.forced and scratch.reanalyzed_all
    assert scratch.analyzed == total and scratch.cached == 0
    assert not pipeline.state.photos[victim.photo_id].is_selected
