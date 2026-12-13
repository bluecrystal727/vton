from io import BytesIO
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from fastapi import HTTPException
from fastapi.responses import FileResponse
from PIL import Image, ImageOps

from .config import IMAGE_ROOT, MAX_IMAGE_BYTES
from .models import utc_now


IMAGE_FORMATS = ("JPEG", "PNG", "WEBP")
MAX_IMAGE_PIXELS = 20_000_000


def read_image(file: BinaryIO, maximum: int = MAX_IMAGE_BYTES) -> Image.Image:
    data = file.read(maximum + 1)
    if len(data) > maximum:
        raise HTTPException(413, "Each image must be 8 MB or smaller.")
    try:
        with Image.open(BytesIO(data), formats=IMAGE_FORMATS) as image:
            if image.width * image.height > MAX_IMAGE_PIXELS or getattr(image, "is_animated", False):
                raise HTTPException(422, "Use a still image with at most 20 megapixels.")
            decoded = ImageOps.exif_transpose(image).convert("RGB")
            decoded.thumbnail((2048, 2048))
            return decoded
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "Upload a valid JPEG, PNG, or WebP image.") from exc


def image_path(relative: str) -> Path:
    path = (IMAGE_ROOT / relative).resolve()
    if not path.is_relative_to(IMAGE_ROOT):
        raise ValueError("Image path is outside the configured data folder")
    return path


def save_image(image: Image.Image, kind: str) -> str:
    if kind not in {"products", "shoppers", "results"}:
        raise ValueError("Unknown image folder")
    month = utc_now().strftime("%Y/%m")
    relative = f"{kind}/{month}/{uuid4().hex}.jpg"
    destination = image_path(relative)
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Only database-backed paths are served. Finish the exclusive write before publishing its path.
    handle = destination.open("xb")
    try:
        with handle:
            image.save(handle, format="JPEG", quality=92)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return relative


def discard_image(relative: str):
    image_path(relative).unlink(missing_ok=True)


def serve_image(relative: str | None, download: str | None = None):
    if relative is None or not (path := image_path(relative)).is_file():
        raise HTTPException(404, "Image is unavailable.")
    return FileResponse(
        path,
        media_type="image/jpeg",
        filename=download,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
