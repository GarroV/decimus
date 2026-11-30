"""Real HEIF decoding, EXIF rotation, compression and corrupt-file refusal."""

import io

import pillow_heif
import pytest
from PIL import Image

from src.mcp.errors import ToolError
from src.mcp.photo_decode import MAX_JPEG_BYTES, prepare_image


def test_heic_bytes_become_jpeg():
    source = Image.new("RGB", (120, 80), (180, 40, 90))
    out = io.BytesIO()
    pillow_heif.from_pillow(source).save(out)
    result = prepare_image(out.getvalue())
    with Image.open(io.BytesIO(result)) as image:
        assert image.format == "JPEG" and image.size == (120, 80)


def test_large_image_is_compressed_and_exif_is_applied():
    source = Image.effect_noise((1800, 1200), 100).convert("RGB")
    exif = source.getexif()
    exif[274] = 6
    out = io.BytesIO()
    source.save(out, "JPEG", quality=100, exif=exif)
    assert len(out.getvalue()) > MAX_JPEG_BYTES
    result = prepare_image(out.getvalue())
    assert len(result) <= MAX_JPEG_BYTES
    with Image.open(io.BytesIO(result)) as image:
        assert image.height > image.width and max(image.size) <= 1600


def test_corrupt_photo_is_refused():
    for raw in (b"not an image", b"\xff\xd8\xffbroken"):
        with pytest.raises(ToolError, match="Файл"):
            prepare_image(raw)
