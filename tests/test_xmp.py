"""XMP sidecar files: standard content, safe merging, no change to the images."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from photoseder.domain.enums import MetadataTarget
from photoseder.orchestrator.pipeline import Pipeline
from photoseder.services.xmp_writer import (
    NS_DC,
    NS_RDF,
    NS_XMP,
    XmpSidecarWriter,
    is_own_keyword,
    sidecar_path,
)


def read_sidecar(path: Path) -> tuple[str, list[str], ET.Element]:
    """Parse a sidecar into (rating, keywords, rdf:Description)."""
    text = path.read_text(encoding="utf-8")
    body = text[text.index("<x:xmpmeta") : text.rindex("</x:xmpmeta>") + len("</x:xmpmeta>")]
    root = ET.fromstring(body)
    description = root.find(f"{{{NS_RDF}}}RDF/{{{NS_RDF}}}Description")
    assert description is not None
    path_to_items = f"{{{NS_DC}}}subject/{{{NS_RDF}}}Bag/{{{NS_RDF}}}li"
    keywords = [li.text or "" for li in description.iterfind(path_to_items)]
    return description.get(f"{{{NS_XMP}}}Rating", ""), keywords, description


def test_sidecar_sits_next_to_the_image_with_the_same_stem() -> None:
    assert sidecar_path(Path("/p/IMG_0001.jpg")) == Path("/p/IMG_0001.xmp")
    assert sidecar_path(Path("/p/IMG_0002.heic")) == Path("/p/IMG_0002.xmp")


def test_writes_rating_and_keywords_in_standard_xmp(pipeline: Pipeline) -> None:
    # Arrange
    photo = next(p for p in pipeline.state.photos.values() if p.name == "a_sharp.jpg")
    path = photo.absolute_path(pipeline.root)
    # Act
    result = XmpSidecarWriter().write(path, photo, "2026-10-15_Morning")
    # Assert
    assert result.status.value == "written"
    rating, keywords, _ = read_sidecar(sidecar_path(path))
    assert rating == str(photo.star_rating)
    assert photo.scene.label in keywords and "2026-10-15_Morning" in keywords
    assert sidecar_path(path).read_text(encoding="utf-8").startswith("<?xpacket begin")


def test_existing_sidecar_is_merged_not_replaced(pipeline: Pipeline) -> None:
    # Arrange: a sidecar from another program with its own property and keywords
    photo = next(p for p in pipeline.state.photos.values() if p.name == "a_sharp.jpg")
    path = photo.absolute_path(pipeline.root)
    existing = (
        '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF '
        'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about="" xmlns:xmp="http://ns.adobe.com/xap/1.0/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:photoshop="http://ns.adobe.com/photoshop/1.0/" xmp:Rating="2" '
        'photoshop:City="Haifa"><dc:subject><rdf:Bag><rdf:li>vacation</rdf:li>'
        "<rdf:li>Weak_1Star</rdf:li></rdf:Bag></dc:subject></rdf:Description>"
        "</rdf:RDF></x:xmpmeta>"
    )
    sidecar_path(path).write_text(existing, encoding="utf-8")
    # Act
    XmpSidecarWriter().write(path, photo, None)
    # Assert
    rating, keywords, description = read_sidecar(sidecar_path(path))
    assert rating == str(photo.star_rating)  # replaced
    assert "vacation" in keywords  # the user's keyword is kept
    assert "Weak_1Star" not in keywords or photo.star_rating == 1  # stale tier is replaced
    assert description.get("{http://ns.adobe.com/photoshop/1.0/}City") == "Haifa"  # untouched


def test_rewriting_does_not_pile_up_keywords(pipeline: Pipeline) -> None:
    # Arrange
    photo = next(p for p in pipeline.state.photos.values() if p.name == "a_sharp.jpg")
    path = photo.absolute_path(pipeline.root)
    writer = XmpSidecarWriter()
    # Act
    writer.write(path, photo, "2026-10-15_Morning")
    first = read_sidecar(sidecar_path(path))[1]
    writer.write(path, photo, "2026-10-15_Morning")
    # Assert
    assert read_sidecar(sidecar_path(path))[1] == first


def test_broken_sidecar_is_reported_not_overwritten(pipeline: Pipeline) -> None:
    # Arrange
    photo = next(iter(pipeline.state.photos.values()))
    path = photo.absolute_path(pipeline.root)
    sidecar_path(path).write_text("this is not xml", encoding="utf-8")
    # Act
    result = XmpSidecarWriter().write(path, photo, None)
    # Assert
    assert result.status.value == "failed"
    assert sidecar_path(path).read_text(encoding="utf-8") == "this is not xml"


def test_own_keyword_detection() -> None:
    assert is_own_keyword("Hero_5Star") and is_own_keyword("2026-10-15_Evening_2")
    assert not is_own_keyword("vacation")


def test_xmp_target_leaves_the_images_untouched(pipeline: Pipeline) -> None:
    # Arrange
    root = pipeline.root
    before = {
        p.name: (p.stat().st_size, p.stat().st_mtime_ns, p.read_bytes())
        for p in root.rglob("*.jpg")
    }
    # Act
    report = pipeline.write_metadata(target=MetadataTarget.XMP)
    # Assert
    assert report.sidecars == len(pipeline.state.photos) and report.written == 0
    after = {
        p.name: (p.stat().st_size, p.stat().st_mtime_ns, p.read_bytes())
        for p in root.rglob("*.jpg")
    }
    assert after == before
    assert len(list(root.rglob("*.xmp"))) == len(pipeline.state.photos)
    assert pipeline.scan_and_analyze().analyzed == 0  # sidecars are not photos


def test_both_target_writes_exif_and_sidecars(pipeline: Pipeline) -> None:
    # Act
    report = pipeline.write_metadata(target=MetadataTarget.BOTH)
    # Assert
    assert report.written == len(pipeline.state.photos)
    assert report.sidecars == len(pipeline.state.photos)
    assert report.failed == 0
