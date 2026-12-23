"""Album goal: pages x photos per page, fit status and suggestions."""

from __future__ import annotations

import pytest

from photoseder.orchestrator.pipeline import Pipeline
from photoseder.services.album_planner import AlbumGoal, FitStatus, assess


def test_goal_target_and_validation() -> None:
    # Arrange / Act
    goal = AlbumGoal(pages=20, photos_per_page=3)

    # Assert
    assert goal.target_photos == 60
    assert AlbumGoal.from_dict(goal.to_dict()) == goal
    assert AlbumGoal.from_dict({}) is None
    with pytest.raises(ValueError):
        AlbumGoal(0, 2)
    with pytest.raises(ValueError):
        AlbumGoal(10, 13)


def test_assess_status_has_a_page_of_slack() -> None:
    # Arrange
    goal = AlbumGoal(10, 2)  # target 20, slack 2

    # Act / Assert
    assert assess(17, goal, 9).status is FitStatus.SHORT
    assert assess(18, goal, 9).status is FitStatus.FIT
    assert assess(22, goal, 11).status is FitStatus.FIT
    assert assess(23, goal, 12).status is FitStatus.OVER
    assert assess(23, goal, 12).difference == 3


def test_goal_and_title_persist(pipeline: Pipeline) -> None:
    # Arrange
    pipeline.set_album_title("  טיול סתיו  ")
    pipeline.set_album_goal(5, 2)

    # Act
    reopened = Pipeline(pipeline.root)

    # Assert
    assert reopened.album_title == "טיול סתיו"
    assert reopened.album_goal == AlbumGoal(5, 2)
    reopened.clear_album_goal()
    assert reopened.album_goal is None and reopened.album_fit() is None


def test_fit_removes_weakest_and_never_unpins(pipeline: Pipeline) -> None:
    # Arrange: ask for far fewer photos than are kept; pin the best one.
    keepers = pipeline.keepers()
    pinned = max(keepers, key=lambda p: p.metrics.overall_score)
    pipeline.set_selected(pinned.photo_id, True)
    pipeline.set_album_goal(1, 2)
    before = len(pipeline.keepers())

    # Act
    changed = pipeline.fit_to_goal()

    # Assert
    after = pipeline.keepers()
    assert before > 2 and len(after) == 2
    assert pinned.photo_id in {p.photo_id for p in after}
    assert pinned.photo_id not in changed
    assert pipeline.album_fit().status is FitStatus.FIT  # type: ignore[union-attr]


def test_fit_adds_best_rejected_and_can_be_undone(pipeline: Pipeline) -> None:
    # Arrange: goal larger than the keepers.
    before = {p.photo_id for p in pipeline.keepers()}
    pipeline.set_album_goal(len(before) + 3, 1)
    additions, removals = pipeline.fit_suggestions()

    # Act
    changed = pipeline.fit_to_goal()

    # Assert
    assert removals == [] and additions
    assert set(changed) == {p.photo_id for p in additions}
    assert {p.photo_id for p in pipeline.keepers()} == before | set(changed)
    pipeline.release_selection(changed)
    assert {p.photo_id for p in pipeline.keepers()} == before


def test_estimated_pages_matches_generated_album(pipeline: Pipeline) -> None:
    # Arrange
    estimate = pipeline.estimated_pages(3)

    # Act
    pages = pipeline.generate_album(max_photos_per_page=3)

    # Assert
    assert estimate == len(pages) > 0


def test_panorama_gets_its_own_page(pipeline: Pipeline) -> None:
    # Arrange: make one kept photo a panorama.
    from photoseder.services.layout_planner import SmartLayoutPlanner

    photo = pipeline.keepers()[0]
    photo.width, photo.height = 3000, 1000

    # Act
    pages = pipeline.generate_album(max_photos_per_page=4)

    # Assert
    assert SmartLayoutPlanner.is_hero(photo, pipeline.state.config)
    page = next(p for p in pages if photo.photo_id in p.photo_ids)
    assert page.photo_ids == [photo.photo_id]


def test_pages_per_event_adds_up_to_the_estimate(pipeline: Pipeline) -> None:
    # Arrange / Act
    per_event = pipeline.pages_per_event(2)

    # Assert
    assert set(per_event) == {c.cluster_id for c in pipeline.state.clusters}
    assert sum(per_event.values()) == pipeline.estimated_pages(2)


def test_five_and_six_photo_pages(pipeline: Pipeline) -> None:
    # Arrange: make every keeper a "general" snapshot so big pages are allowed.
    from photoseder.domain.enums import LayoutTemplate, SceneType
    from photoseder.services.exporter import cell_sizes_mm

    for photo in pipeline.state.photos.values():
        photo.scene = SceneType.GENERAL
        photo.width, photo.height = 1600, 1067  # no panoramas

    # Act
    six = pipeline.generate_album(max_photos_per_page=6)

    # Assert
    assert max(len(p.photo_ids) for p in six) >= 5
    assert {p.template for p in six} & {LayoutTemplate.FIVE_FEATURE, LayoutTemplate.SIX_GRID}
    assert all(len(p.photo_ids) <= p.template.capacity for p in six)
    assert len(cell_sizes_mm(LayoutTemplate.FIVE_FEATURE, 297, 210, False)) == 5
    assert len(cell_sizes_mm(LayoutTemplate.SIX_GRID, 297, 210, False)) == 6


def test_big_templates_are_rendered_in_the_export(pipeline: Pipeline) -> None:
    # Arrange
    from photoseder.domain.enums import SceneType
    from photoseder.services.interfaces import ExportOptions

    for photo in pipeline.state.photos.values():
        photo.scene = SceneType.GENERAL
    pipeline.generate_album(max_photos_per_page=6)

    # Act
    html = pipeline.export_album(ExportOptions()).read_text(encoding="utf-8")

    # Assert
    assert ".six_grid" in html and ".five_feature" in html


def test_pages_with_up_to_twelve_photos(pipeline: Pipeline) -> None:
    # Arrange
    from photoseder.domain.enums import LayoutTemplate, SceneType
    from photoseder.services.exporter import cell_sizes_mm
    from photoseder.services.layout_planner import SmartLayoutPlanner

    for photo in pipeline.state.photos.values():
        photo.scene = SceneType.GENERAL
        photo.width, photo.height = 1600, 1067
    planner = SmartLayoutPlanner()
    photos = list(pipeline.state.photos.values())

    # Act / Assert: the smallest grid that holds the photos, never too small.
    for count, expected in [(7, 8), (8, 8), (9, 9), (10, 10), (11, 12), (12, 12)]:
        template = planner.choose_template([photos[0]] * count)
        assert template.capacity == expected
        assert len(cell_sizes_mm(template, 297, 210, False)) == template.capacity
    pages = pipeline.generate_album(max_photos_per_page=12, chapter_breaks=False)
    assert max(len(p.photo_ids) for p in pages) >= 8
    assert LayoutTemplate.GRID_12.capacity == 12


def test_spread_quota_is_proportional_and_respects_caps() -> None:
    # Arrange
    from photoseder.services.album_planner import spread_quota

    counts = {"a": 30, "b": 10, "c": 0}
    caps = {"a": 40, "b": 10, "c": 2}

    # Act
    quota = spread_quota(counts, 20, caps)

    # Assert
    assert sum(quota.values()) == 20
    assert quota["a"] > quota["b"] >= 1 and quota["c"] <= 2
    assert all(quota[k] <= caps[k] for k in caps)
    assert sum(spread_quota(counts, 999, caps).values()) == sum(caps.values())


def test_day_quotas_trim_a_day_and_keep_pinned_photos(pipeline: Pipeline) -> None:
    # Arrange: pick the day with the most keepers; pin its best photo.
    from photoseder.orchestrator.pipeline import GroupBy

    busiest = max(pipeline.unit_overview(GroupBy.DAY), key=lambda u: u.kept)
    assert busiest.kept >= 2
    on_day = [p for p in pipeline.keepers() if p.captured_at.date().isoformat() == busiest.key]
    pinned = max(on_day, key=lambda p: p.metrics.overall_score)
    pipeline.set_selected(pinned.photo_id, True)

    # Act
    changed = pipeline.apply_quotas({busiest.key: 1}, GroupBy.DAY)

    # Assert
    left = [p for p in pipeline.keepers() if p.captured_at.date().isoformat() == busiest.key]
    assert [p.photo_id for p in left] == [pinned.photo_id]
    assert len(changed) == busiest.kept - 1
    pipeline.release_selection(changed)
    assert [u for u in pipeline.unit_overview(GroupBy.DAY) if u.key == busiest.key][0].kept >= 1


def test_event_quotas_work_inside_a_day(pipeline: Pipeline) -> None:
    # Arrange: the sample library has several events on its first day.
    from photoseder.orchestrator.pipeline import GroupBy

    events = pipeline.unit_overview(GroupBy.EVENT)
    days = pipeline.unit_overview(GroupBy.DAY)
    assert len(events) > len(days)
    first_day = days[0].key
    day_events = [e for e in events if first_day in e.title]
    assert len(day_events) >= 2
    target = day_events[0]
    before_other = [e.kept for e in day_events[1:]]

    # Act
    pipeline.apply_quotas({target.key: 1}, GroupBy.EVENT)

    # Assert: only the chosen event changed.
    after = {e.key: e.kept for e in pipeline.unit_overview(GroupBy.EVENT)}
    assert after[target.key] == min(1, target.available)
    assert [after[e.key] for e in day_events[1:]] == before_other


def test_suggested_quotas_follow_the_goal(pipeline: Pipeline) -> None:
    # Arrange
    from photoseder.orchestrator.pipeline import GroupBy

    pipeline.set_album_goal(1, 4)

    # Act
    by_day = pipeline.suggested_quotas(GroupBy.DAY)
    by_event = pipeline.suggested_quotas(GroupBy.EVENT)

    # Assert
    assert by_day and sum(by_day.values()) <= 4 and sum(by_event.values()) <= 4
    assert all(u.available >= by_day[u.key] for u in pipeline.unit_overview(GroupBy.DAY))
