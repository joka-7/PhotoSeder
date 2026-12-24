"""HEIC/HEIF (iPhone) photos: teaches Pillow to open them.

``pi-heif`` only decodes. The larger ``pillow-heif`` also encodes, but ships an
encoder under the GPL, so it is used only when the user installed it.
"""

from __future__ import annotations

HEIC_AVAILABLE = False
"""Whether HEIC files can be opened on this computer."""

try:
    from pi_heif import register_heif_opener
except ImportError:  # pragma: no cover - depends on the local environment
    try:
        from pillow_heif import register_heif_opener
    except ImportError:
        register_heif_opener = None

if register_heif_opener is not None:
    register_heif_opener()
    HEIC_AVAILABLE = True
