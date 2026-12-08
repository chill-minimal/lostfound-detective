"""Image validation and storage (Cloud Storage in production, memory locally)."""

from __future__ import annotations

import threading
from typing import Final, Protocol, override

from app.models import new_id

# Magic-byte signatures: we trust file contents, never the client's filename or header.
SIGNATURES: Final[tuple[tuple[bytes, str], ...]] = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
)


class ImageRejectedError(ValueError):
    """Raised when an upload is not an acceptable image."""


def detect_image_type(data: bytes, max_bytes: int) -> str:
    """Return the MIME type of a JPEG/PNG/WebP image or raise ImageRejectedError."""
    if not data:
        raise ImageRejectedError("The image is empty.")
    if len(data) > max_bytes:
        raise ImageRejectedError(f"Images must be under {max_bytes // (1024 * 1024)} MB.")
    for signature, mime in SIGNATURES:
        if data.startswith(signature):
            return mime
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    raise ImageRejectedError("Only JPEG, PNG or WebP images are accepted.")


class ImageStore(Protocol):
    """Where item photos are kept."""

    def put(self, data: bytes, mime_type: str) -> str:
        """Store a photo and return its ID."""

    def get(self, image_id: str) -> tuple[bytes, str] | None:
        """A stored photo and its MIME type, or None."""


class InMemoryImageStore(ImageStore):
    """Photos kept in memory, for local runs and tests."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._images: dict[str, tuple[bytes, str]] = {}

    @override
    def put(self, data: bytes, mime_type: str) -> str:
        image_id = new_id("img")
        with self._lock:
            self._images[image_id] = (data, mime_type)
        return image_id

    @override
    def get(self, image_id: str) -> tuple[bytes, str] | None:
        with self._lock:
            return self._images.get(image_id)


class CloudStorageImageStore(ImageStore):
    """Private bucket; images are streamed through the API, never made public."""

    def __init__(self, bucket_name: str, project_id: str) -> None:
        from google.cloud.storage import Client  # lazy import: tests never need the SDK

        self._bucket = Client(project=project_id or None).bucket(bucket_name)

    @override
    def put(self, data: bytes, mime_type: str) -> str:
        image_id = new_id("img")
        self._bucket.blob(f"items/{image_id}").upload_from_string(data, content_type=mime_type)
        return image_id

    @override
    def get(self, image_id: str) -> tuple[bytes, str] | None:
        from google.api_core.exceptions import NotFound

        try:
            data = self._bucket.blob(f"items/{image_id}").download_as_bytes()
        except NotFound:
            return None
        return data, detect_image_type(data, max_bytes=len(data))
