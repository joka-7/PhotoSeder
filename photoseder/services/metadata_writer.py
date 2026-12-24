"""Lossless EXIF rating and keyword injection for JPEG files (``piexif``).

How it stays lossless:
    A JPEG file is a sequence of segments. EXIF metadata lives in the APP1
    segment, separate from the entropy-coded pixel data. ``piexif.insert``
    replaces only that segment and copies every other byte verbatim, so the
    image is never decoded or re-encoded and no quality is lost.

Tags written (all in the 0th IFD):
    * ``Rating`` (0x4746): 1-5 stars.
    * ``RatingPercent`` (0x4749): the Windows convention 1, 25, 50, 75, 99.
    * ``XPKeywords`` (0x9C9E): ``;``-separated keywords encoded as UTF-16LE
      with a terminating NUL, the encoding Windows Explorer expects and Linux
      tools (exiftool, digiKam) read.
    * ``ImageDescription`` (0x010E): a ``[PhotoSeder: ...]`` summary. An
      existing caption is preserved after the summary, and re-tagging replaces
      only the bracketed part.

Write safety:
    The new file is assembled in memory, written to a temporary file in the
    same directory and swapped in with ``os.replace``; an interrupted write
    can never leave a truncated original. The original access/modification
    times are restored afterwards.

    A file whose existing EXIF block cannot be read back completely is left
    alone and reported as failed: writing a fresh block would erase the capture
    date, the location and everything else the camera stored.
"""

from __future__ import annotations

import io
import os
import re
import struct
from pathlib import Path

import piexif
from PIL import Image

from photoseder.domain.models import JPEG_EXTENSIONS, PhotoItem
from photoseder.services.interfaces import MetadataStatus, MetadataWriteResult

RATING_PERCENT: dict[int, int] = {1: 1, 2: 25, 3: 50, 4: 75, 5: 99}
QUALITY_TIERS: dict[int, str] = {
    5: "Hero_5Star",
    4: "Great_4Star",
    3: "Good_3Star",
    2: "Fair_2Star",
    1: "Weak_1Star",
}

_DESCRIPTION_PATTERN = re.compile(rb"^\[PhotoSeder: [^\]]*\]\s*")
# One-byte EXIF tags that some cameras store as a number, which makes
# ``piexif.dump`` fail. They are converted, not dropped.
_ONE_BYTE_EXIF_TAGS = (piexif.ExifIFD.SceneType, piexif.ExifIFD.FileSource)
_EXIF_POINTER, _GPS_POINTER = 0x8769, 0x8825
_EXIF_ERRORS = (ValueError, KeyError, TypeError, struct.error, piexif.InvalidImageDataError)


class UnreadableExifError(ValueError):
    """The file has EXIF data that would be lost by rewriting it."""


def _camera_facts(jpeg_bytes: bytes) -> dict[tuple[int, int], object]:
    """The camera's own tags as Pillow reads them, keyed by ``(ifd, tag)``."""
    with Image.open(io.BytesIO(jpeg_bytes)) as image:
        exif = image.getexif()
        facts = {(0, tag): value for tag, value in exif.items() if tag not in _CHANGING_TAGS}
        for pointer in (_EXIF_POINTER, _GPS_POINTER):
            facts.update({(pointer, tag): value for tag, value in exif.get_ifd(pointer).items()})
    return facts


#: Tags PhotoSeder writes, and offsets that move when the block is rewritten.
_CHANGING_TAGS = frozenset(
    {
        piexif.ImageIFD.Rating,
        piexif.ImageIFD.RatingPercent,
        piexif.ImageIFD.XPKeywords,
        piexif.ImageIFD.ImageDescription,
        _EXIF_POINTER,
        _GPS_POINTER,
    }
)


def build_keywords(photo: PhotoItem, cluster_title: str | None) -> list[str]:
    """Return the keywords for a photo: scene, quality tier and event."""
    keywords = [photo.scene.label, QUALITY_TIERS[photo.star_rating]]
    if cluster_title:
        keywords.append(cluster_title)
    return keywords


def encode_xp_keywords(keywords: list[str]) -> bytes:
    """Encode keywords as a NUL-terminated UTF-16LE ``XPKeywords`` value."""
    return ";".join(keywords).encode("utf-16-le") + b"\x00\x00"


def decode_xp_keywords(raw: bytes | tuple[int, ...]) -> list[str]:
    """Decode an ``XPKeywords`` value back into a keyword list."""
    text = bytes(raw).decode("utf-16-le", errors="ignore").rstrip("\x00")
    return [keyword for keyword in text.split(";") if keyword]


class ExifMetadataWriter:
    """Writes star ratings and scene keywords into JPEG EXIF, losslessly."""

    def write(self, path: Path, photo: PhotoItem, cluster_title: str | None) -> MetadataWriteResult:
        """Write rating and keywords for one photo.

        Args:
            path: Absolute path of the image file.
            photo: Source of the rating and scene type.
            cluster_title: Event name added as a keyword, if any.

        Returns:
            ``WRITTEN`` on success, ``SKIPPED`` for non-JPEG files and
            ``FAILED`` (with the reason) when the file cannot be updated.
        """
        if path.suffix.lower() not in JPEG_EXTENSIONS:
            return MetadataWriteResult(
                MetadataStatus.SKIPPED, f"{path.suffix or 'file'}: EXIF needs JPEG"
            )
        try:
            original = path.read_bytes()
            stat = path.stat()
            exif_bytes = self._build_exif(original, photo, cluster_title)
            output = io.BytesIO()
            piexif.insert(exif_bytes, original, output)
            self._check_nothing_lost(original, output.getvalue())

            temporary = path.with_name(f".{path.name}.photoseder_tmp")
            try:
                temporary.write_bytes(output.getvalue())
                os.replace(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        except (OSError, *_EXIF_ERRORS) as exc:
            return MetadataWriteResult(MetadataStatus.FAILED, str(exc))
        return MetadataWriteResult(MetadataStatus.WRITTEN)

    def _build_exif(self, jpeg_bytes: bytes, photo: PhotoItem, cluster_title: str | None) -> bytes:
        """Merge PhotoSeder's tags into the file's existing EXIF block."""
        try:
            exif = piexif.load(jpeg_bytes)
        except _EXIF_ERRORS as exc:
            raise UnreadableExifError(
                "The photo information (EXIF) in this file is damaged; the file was left as it is"
            ) from exc
        for ifd in ("0th", "Exif", "GPS", "1st", "Interop"):
            exif.setdefault(ifd, {})
        exif.setdefault("thumbnail", None)

        keywords = build_keywords(photo, cluster_title)
        zeroth = exif["0th"]
        zeroth[piexif.ImageIFD.Rating] = photo.star_rating
        zeroth[piexif.ImageIFD.RatingPercent] = RATING_PERCENT[photo.star_rating]
        zeroth[piexif.ImageIFD.XPKeywords] = encode_xp_keywords(keywords)
        zeroth[piexif.ImageIFD.ImageDescription] = self._description(
            zeroth.get(piexif.ImageIFD.ImageDescription), photo, cluster_title
        )

        try:
            return piexif.dump(exif)
        except _EXIF_ERRORS:
            # Repair the known offenders and drop the embedded thumbnail (it can
            # always be made again from the picture), then retry once.
            for tag in _ONE_BYTE_EXIF_TAGS:
                value = exif["Exif"].get(tag)
                if isinstance(value, int):
                    exif["Exif"][tag] = bytes([value & 0xFF])
            exif["1st"] = {}
            exif["thumbnail"] = None
            return piexif.dump(exif)

    @staticmethod
    def _check_nothing_lost(before: bytes, after: bytes) -> None:
        """Raise when a tag that was readable before the write is not there after it."""
        missing = _camera_facts(before).keys() - _camera_facts(after).keys()
        if missing:
            raise UnreadableExifError(
                "Writing would lose photo information (EXIF); the file was left as it is"
            )

    @staticmethod
    def _description(
        existing: bytes | str | None, photo: PhotoItem, cluster_title: str | None
    ) -> bytes:
        """Build ``ImageDescription``, preserving any user caption byte for byte.

        The caption may be in any encoding (old Hebrew captions often are not
        UTF-8), so it is never decoded.
        """
        if isinstance(existing, str):
            existing = existing.encode("utf-8")
        caption = _DESCRIPTION_PATTERN.sub(b"", (existing or b"").strip(b"\x00 "))
        parts = [
            f"Scene={photo.scene.label}",
            f"Tier={QUALITY_TIERS[photo.star_rating]}",
        ]
        if cluster_title:
            parts.append(f"Event={cluster_title.replace(']', ')')}")
        summary = f"[PhotoSeder: {'; '.join(parts)}]"
        return (summary.encode("utf-8") + b" " + caption).strip()
