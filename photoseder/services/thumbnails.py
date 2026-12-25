"""Upright image loading, JPEG encoding and an on-disk thumbnail cache.

The Streamlit gallery would be unusably slow if it decoded full-resolution
photos on every rerun. :class:`ThumbnailCache` stores one small JPEG per photo
in ``<folder>/.photoseder_cache/thumbs/``. The cache key combines the stable
``photo_id`` with the file's modification time, so a thumbnail survives file
moves and is rebuilt only when the photo itself changes.

JPEG sources are decoded with Pillow's ``draft`` mode, which asks the decoder
for a 1/2, 1/4 or 1/8 scale image directly from the DCT coefficients — far
faster than decoding at full size and shrinking afterwards.
"""

from __future__ import annotations

import base64
import io
import threading
from pathlib import Path

from PIL import Image, ImageOps

import photoseder.services.heic  # noqa: F401  (Pillow learns to open HEIC)
from photoseder.domain.models import PhotoItem
from photoseder.services.safe_files import replace_file

CACHE_DIRNAME = ".photoseder_cache"
THUMBNAIL_EDGE = 512
#: Long edge of the small pictures in rows (days, folders, album pages).
SMALL_EDGE = 190
#: Long edge of the picture shown when photos are reviewed one by one.
LARGE_EDGE = 1600

# Pillow refuses images of more than twice this many pixels. Its default stops
# at 179 megapixels, below what 200-megapixel phone cameras produce.
Image.MAX_IMAGE_PIXELS = 150_000_000


def load_upright_rgb(path: Path, max_edge: int) -> Image.Image:
    """Load an image as upright RGB, downscaled to ``max_edge``.

    Args:
        path: Image file (Unicode paths are supported by Pillow natively).
        max_edge: Maximum width and height of the result in pixels.

    Returns:
        An RGB image with the EXIF orientation applied.

    Raises:
        OSError: If the file cannot be read or decoded.
    """
    try:
        with Image.open(path) as image:
            image.draft("RGB", (max_edge, max_edge))
            upright = ImageOps.exif_transpose(image)
            upright.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
            return upright.convert("RGB")
    except Image.DecompressionBombError as exc:
        raise OSError(f"The image is too large to open: {exc}") from exc


def encode_jpeg(image: Image.Image, quality: int) -> bytes:
    """Encode an RGB image as JPEG bytes."""
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality, optimize=True)
    return buffer.getvalue()


def jpeg_data_uri(data: bytes) -> str:
    """Wrap JPEG bytes in a ``data:`` URI for embedding in HTML."""
    return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")


class ThumbnailCache:
    """Creates and serves cached thumbnails for one project folder."""

    def __init__(
        self,
        root: Path,
        edge: int = THUMBNAIL_EDGE,
        folder: str = "thumbs",
        source: ThumbnailCache | None = None,
    ) -> None:
        """Bind the cache to a project folder.

        Args:
            root: Project folder.
            edge: Long edge of generated thumbnails in pixels.
            folder: Sub-folder of the cache; each size needs its own.
            source: Cache of larger thumbnails to shrink, instead of decoding
                the photos themselves.
        """
        self._source = source
        self._root = root
        self._edge = edge
        self._directory = root / CACHE_DIRNAME / folder

    def path_for(self, photo: PhotoItem) -> Path | None:
        """Return the thumbnail file for a photo, creating it if needed.

        Args:
            photo: Photo to render.

        Returns:
            Path of the cached JPEG, or ``None`` if the source is unreadable.
        """
        target = self._directory / f"{photo.photo_id}_{photo.mtime_ns}.jpg"
        if target.is_file():
            return target
        try:
            larger = self._source.path_for(photo) if self._source is not None else None
            image = load_upright_rgb(larger or photo.absolute_path(self._root), self._edge)
            self._directory.mkdir(parents=True, exist_ok=True)
            for stale in self._directory.glob(f"{photo.photo_id}_*.jpg"):
                stale.unlink(missing_ok=True)
            # A background thread may be making the same thumbnail right now.
            partial = target.with_name(f"{target.name}.{threading.get_ident()}.part")
            partial.write_bytes(encode_jpeg(image, quality=82))
            replace_file(partial, target)
        except (OSError, ValueError):
            return None
        return target

    def data_uri(self, photo: PhotoItem) -> str:
        """Return the thumbnail as a ``data:`` URI (empty if unreadable)."""
        path = self.path_for(photo)
        if path is None:
            return ""
        try:
            return jpeg_data_uri(path.read_bytes())
        except OSError:
            return ""
