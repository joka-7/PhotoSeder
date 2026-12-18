"""XMP sidecar files: ratings and keywords next to the image, in a standard format.

For ``IMG_0001.jpg`` this writes ``IMG_0001.xmp`` (the convention used by
Lightroom, Bridge and Camera Raw; digiKam reads it too) holding

* ``xmp:Rating`` - the 1-5 star rating, and
* ``dc:subject`` - the keywords (scene, quality tier, event).

Why a sidecar: it works for every format PhotoSeder reads (JPEG, PNG, HEIC and
RAW alike), never touches the image, so it cannot break hard links or change a
file's fingerprint, and it leaves EXIF alone.

An existing sidecar is merged, not replaced: every other property in it (and
keywords the user added) is kept; only the rating and PhotoSeder's own keyword
kinds are updated. The file is replaced atomically.
"""

from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from photoseder.domain.enums import SceneType
from photoseder.domain.models import PhotoItem
from photoseder.services.interfaces import MetadataStatus, MetadataWriteResult
from photoseder.services.metadata_writer import QUALITY_TIERS, build_keywords

NS_X = "adobe:ns:meta/"
NS_RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
NS_XMP = "http://ns.adobe.com/xap/1.0/"
NS_DC = "http://purl.org/dc/elements/1.1/"

ET.register_namespace("x", NS_X)
ET.register_namespace("rdf", NS_RDF)
ET.register_namespace("xmp", NS_XMP)
ET.register_namespace("dc", NS_DC)

_RATING = f"{{{NS_XMP}}}Rating"
_SUBJECT = f"{{{NS_DC}}}subject"
_BAG = f"{{{NS_RDF}}}Bag"
_LI = f"{{{NS_RDF}}}li"
_DESCRIPTION = f"{{{NS_RDF}}}Description"

_EVENT_TITLE = re.compile(r"^\d{4}-\d{2}-\d{2}_(Morning|Afternoon|Evening|Night)(_\d+)?$")
_OWN_KEYWORDS = {*QUALITY_TIERS.values(), *(scene.label for scene in SceneType)}

_TEMPLATE = (
    '<x:xmpmeta xmlns:x="adobe:ns:meta/" x:xmptk="PhotoSeder">'
    '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
    '<rdf:Description rdf:about="" xmlns:xmp="http://ns.adobe.com/xap/1.0/" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/"/>'
    "</rdf:RDF></x:xmpmeta>"
)


def sidecar_path(image: Path) -> Path:
    """Where the sidecar of an image lives: same folder, same name, ``.xmp``."""
    return image.with_suffix(".xmp")


def is_own_keyword(keyword: str) -> bool:
    """Whether a keyword is one PhotoSeder writes (and may therefore replace)."""
    return keyword in _OWN_KEYWORDS or bool(_EVENT_TITLE.match(keyword))


def _load(path: Path) -> ET.ElementTree:
    """Parse an existing sidecar, or start a fresh one."""
    try:
        return ET.ElementTree(ET.fromstring(path.read_bytes()))
    except FileNotFoundError:
        return ET.ElementTree(ET.fromstring(_TEMPLATE))


def _description(tree: ET.ElementTree) -> ET.Element:
    """The ``rdf:Description`` that holds the properties, created if missing."""
    root = tree.getroot()
    rdf = root.find(f"{{{NS_RDF}}}RDF")
    if rdf is None:
        raise ValueError("Not an XMP file: no rdf:RDF element")
    description = rdf.find(_DESCRIPTION)
    if description is None:
        description = ET.SubElement(rdf, _DESCRIPTION, {f"{{{NS_RDF}}}about": ""})
    return description


def update_sidecar(tree: ET.ElementTree, rating: int, keywords: list[str]) -> None:
    """Set the rating and merge the keywords into ``tree`` in place."""
    description = _description(tree)

    # Adobe tools write simple properties as attributes or as child elements.
    description.attrib.pop(_RATING, None)
    for element in description.findall(_RATING):
        description.remove(element)
    description.set(_RATING, str(rating))

    subject = description.find(_SUBJECT)
    kept: list[str] = []
    if subject is not None:
        for item in subject.iter(_LI):
            text = (item.text or "").strip()
            if text and not is_own_keyword(text) and text not in kept:
                kept.append(text)
        description.remove(subject)
    subject = ET.SubElement(description, _SUBJECT)
    bag = ET.SubElement(subject, _BAG)
    for keyword in [*kept, *keywords]:
        ET.SubElement(bag, _LI).text = keyword


class XmpSidecarWriter:
    """Writes ratings and keywords into ``.xmp`` sidecar files."""

    def write(self, path: Path, photo: PhotoItem, cluster_title: str | None) -> MetadataWriteResult:
        """Write (or update) the sidecar of one image.

        Args:
            path: Absolute path of the image file (the sidecar is created beside it).
            photo: Source of the rating and scene type.
            cluster_title: Event name added as a keyword, if any.

        Returns:
            ``WRITTEN`` on success, ``FAILED`` (with the reason) when the sidecar
            cannot be read or written.
        """
        target = sidecar_path(path)
        try:
            tree = _load(target)
            update_sidecar(tree, photo.star_rating, build_keywords(photo, cluster_title))
            ET.indent(tree, space="  ")
            data = (
                b'<?xpacket begin="\xef\xbb\xbf" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
                + ET.tostring(tree.getroot(), encoding="utf-8")
                + b'\n<?xpacket end="w"?>\n'
            )
            temporary = target.with_name(f".{target.name}.photoseder_tmp")
            try:
                temporary.write_bytes(data)
                os.replace(temporary, target)
            finally:
                temporary.unlink(missing_ok=True)
        except (OSError, ET.ParseError, ValueError) as exc:
            return MetadataWriteResult(MetadataStatus.FAILED, f"{target.name}: {exc}")
        return MetadataWriteResult(MetadataStatus.WRITTEN)
