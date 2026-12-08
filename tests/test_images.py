import pytest

from app.services.images import ImageRejectedError, InMemoryImageStore, detect_image_type


@pytest.mark.parametrize(
    ("data", "mime"),
    [
        (b"\xff\xd8\xff\xe0rest", "image/jpeg"),
        (b"\x89PNG\r\n\x1a\nrest", "image/png"),
        (b"RIFF\x00\x00\x00\x00WEBPVP8 ", "image/webp"),
    ],
)
def test_detects_supported_images(data, mime):
    assert detect_image_type(data, 1024) == mime


@pytest.mark.parametrize("data", [b"", b"GIF89a....", b"%PDF-1.7"])
def test_rejects_unsupported_or_empty(data):
    with pytest.raises(ImageRejectedError):
        detect_image_type(data, 1024)


def test_rejects_oversized():
    with pytest.raises(ImageRejectedError, match="under"):
        detect_image_type(b"\xff\xd8\xff" + b"0" * 2000, 1024)


def test_memory_store_round_trip():
    store = InMemoryImageStore()
    image_id = store.put(b"abc", "image/png")
    assert store.get(image_id) == (b"abc", "image/png")
    assert store.get("img_missing") is None
