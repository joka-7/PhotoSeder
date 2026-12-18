"""The face-aware focal point keeps people's heads inside cropped album tiles."""

from __future__ import annotations

from photoseder.domain.models import FaceBox, PhotoItem, focal_point
from photoseder.orchestrator.pipeline import Pipeline


def test_no_faces_means_the_middle() -> None:
    assert focal_point([]) == (50.0, 50.0)


def test_focal_point_is_the_face_centre_weighted_by_size() -> None:
    # Arrange: a big face centred at (25%, 20%) and a much smaller one at (75%, 60%)
    big = FaceBox(0.15, 0.10, 0.20, 0.20, eyes_detected=2)
    small = FaceBox(0.725, 0.575, 0.05, 0.05, eyes_detected=2)
    # Act
    x, y = focal_point([big])
    # Assert
    assert (x, y) == (25.0, 20.0)
    wx, wy = focal_point([big, small])
    assert 25.0 < wx < 30.0 and 20.0 < wy < 23.0  # pulled slightly toward the small face


def test_focal_point_is_stored_and_survives_a_reload(pipeline: Pipeline) -> None:
    # Arrange
    photo = next(iter(pipeline.state.photos.values()))
    photo.metrics.faces = [FaceBox(0.1, 0.1, 0.2, 0.2, eyes_detected=2)]
    photo.focal_x, photo.focal_y = focal_point(photo.metrics.faces)
    # Act
    again = PhotoItem.from_dict(photo.to_dict())
    # Assert
    assert (again.focal_x, again.focal_y) == (20.0, 20.0)


def test_old_state_without_focal_fields_derives_it_from_stored_faces(pipeline: Pipeline) -> None:
    # Arrange
    photo = next(iter(pipeline.state.photos.values()))
    photo.metrics.faces = [FaceBox(0.5, 0.0, 0.2, 0.2, eyes_detected=2)]
    data = photo.to_dict()
    data.pop("focal_x")
    data.pop("focal_y")
    # Act
    loaded = PhotoItem.from_dict(data)
    # Assert
    assert (loaded.focal_x, loaded.focal_y) == (60.0, 10.0)


def test_album_tiles_use_the_focal_point_as_object_position(pipeline: Pipeline) -> None:
    # Arrange
    photo = next(p for p in pipeline.state.photos.values() if p.is_selected)
    photo.focal_x, photo.focal_y = 12.5, 30.0
    pipeline.generate_album()
    # Act
    html = pipeline.export_album().read_text(encoding="utf-8")
    # Assert
    assert "object-position: 12.5% 30.0%;" in html
    assert 'style="object-position: 50.0% 50.0%;"' in html
