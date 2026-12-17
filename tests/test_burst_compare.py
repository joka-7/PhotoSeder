"""Side-by-side burst comparison and the one-click swap."""

from __future__ import annotations

import dataclasses

import pytest

from photoseder.domain.enums import RejectionCategory
from photoseder.orchestrator.pipeline import Pipeline


def named(pipe: Pipeline, name: str):  # noqa: ANN201
    return next(p for p in pipe.state.photos.values() if p.name == name)


def test_the_winner_of_a_burst_is_found_from_a_rejected_shot(pipeline: Pipeline) -> None:
    # Arrange
    loser, winner = named(pipeline, "e_burst2.jpg"), named(pipeline, "e_burst1.jpg")
    # Act / Assert
    assert pipeline.burst_winner(loser.photo_id) is winner
    assert pipeline.burst_winner(named(pipeline, "a_sharp.jpg").photo_id) is None  # no burst


def test_swap_keeps_the_other_shot_and_locks_both_decisions(pipeline: Pipeline) -> None:
    # Arrange
    loser, winner = named(pipeline, "e_burst2.jpg"), named(pipeline, "e_burst1.jpg")
    # Act
    rejected = pipeline.swap_burst_winner(loser.photo_id)
    # Assert
    assert rejected is winner
    assert loser.is_selected and loser.selection_locked
    assert not winner.is_selected and winner.selection_locked
    assert winner.rejection_category is RejectionCategory.DUPLICATE


def test_swap_survives_a_settings_change(pipeline: Pipeline) -> None:
    # Arrange
    loser, winner = named(pipeline, "e_burst2.jpg"), named(pipeline, "e_burst1.jpg")
    pipeline.swap_burst_winner(loser.photo_id)
    # Act: re-score with other thresholds, twice
    pipeline.update_config(dataclasses.replace(pipeline.state.config, reject_threshold=0.5))
    pipeline.update_config(dataclasses.replace(pipeline.state.config, reject_threshold=0.3))
    # Assert
    assert loser.is_selected and not winner.is_selected


def test_swap_can_be_swapped_back(pipeline: Pipeline) -> None:
    # Arrange
    first, second = named(pipeline, "e_burst1.jpg"), named(pipeline, "e_burst2.jpg")
    pipeline.swap_burst_winner(second.photo_id)
    # Act
    pipeline.swap_burst_winner(first.photo_id)
    # Assert
    assert first.is_selected and not second.is_selected


def test_swap_rejects_a_photo_that_is_already_kept(pipeline: Pipeline) -> None:
    kept = named(pipeline, "e_burst1.jpg")
    with pytest.raises(ValueError):
        pipeline.swap_burst_winner(kept.photo_id)


def test_swap_updates_the_album(pipeline: Pipeline) -> None:
    # Arrange
    pipeline.generate_album()
    loser, winner = named(pipeline, "e_burst2.jpg"), named(pipeline, "e_burst1.jpg")
    on_pages = {pid for page in pipeline.state.pages for pid in page.photo_ids}
    assert winner.photo_id in on_pages
    # Act
    pipeline.swap_burst_winner(loser.photo_id)
    # Assert
    on_pages = {pid for page in pipeline.state.pages for pid in page.photo_ids}
    assert winner.photo_id not in on_pages
