"""Bounded inline photo decoding: byte signatures, EXIF rotation and JPEG compression."""

import io
import threading

from PIL import Image, ImageOps, UnidentifiedImageError

from src.db import previews  # registers the existing HEIF decoder
from src.db.photo_intake import sniff_image

from .errors import ToolError

MAX_INPUT_BYTES = 6_000_000
MAX_JPEG_BYTES = 700_000
MAX_PIXELS = 25_000_000
_DECODE = threading.Lock()


def prepare_image(data: bytes) -> bytes:
    """Normalize a phone photo within fixed byte/pixel limits before database work."""
    if sniff_image(data) is None:
        raise ToolError("Файл не является изображением JPEG, PNG, WebP или HEIC/HEIF")
    if len(data) > MAX_INPUT_BYTES:
        raise ToolError("Фото больше 6 МБ: передайте оригинал через import_upload_photos")
    if not _DECODE.acquire(timeout=5):
        raise ToolError("Обработка другого фото ещё идёт. Повторите загрузку кадра")
    try:
        try:
            with Image.open(io.BytesIO(data)) as source:
                if source.width * source.height > MAX_PIXELS:
                    raise ToolError("Фото больше 25 Мп: уменьшите разрешение перед загрузкой")
                image = ImageOps.exif_transpose(source).convert("RGB")
            image.thumbnail((previews.PREVIEW_MAX_SIDE,) * 2, Image.Resampling.LANCZOS)
            for _ in range(5):
                for quality in (85, 75, 65, 55, 45, 35):
                    out = io.BytesIO()
                    image.save(out, "JPEG", quality=quality, optimize=True, progressive=True)
                    if out.tell() <= MAX_JPEG_BYTES:
                        return out.getvalue()
                image.thumbnail(
                    (int(image.width * 0.75), int(image.height * 0.75)), Image.Resampling.LANCZOS
                )
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
            raise ToolError("Файл повреждён или не читается как изображение") from None
        raise ToolError("Фото не удалось сжать до 700 КБ: передайте через import_upload_photos")
    finally:
        _DECODE.release()
