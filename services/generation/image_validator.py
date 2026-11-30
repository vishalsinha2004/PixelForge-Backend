import io
from dataclasses import dataclass

from PIL import Image, UnidentifiedImageError

MAX_IMAGE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_FORMATS = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "WEBP": "image/webp",
}


class ImageValidationError(Exception):
    """Raised when an uploaded screenshot fails validation."""


@dataclass(frozen=True)
class ValidatedImage:
    content: bytes
    mime_type: str
    width: int
    height: int


class ImageValidator:
    @staticmethod
    def validate(uploaded_file) -> ValidatedImage:
        if uploaded_file is None:
            raise ImageValidationError("A screenshot image file is required.")

        if uploaded_file.size > MAX_IMAGE_SIZE_BYTES:
            raise ImageValidationError(
                "Screenshot exceeds the maximum allowed size of 10 MB."
            )

        raw_bytes = uploaded_file.read()
        if not raw_bytes:
            raise ImageValidationError("Uploaded screenshot file is empty.")

        if len(raw_bytes) > MAX_IMAGE_SIZE_BYTES:
            raise ImageValidationError(
                "Screenshot exceeds the maximum allowed size of 10 MB."
            )

        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                img.verify()

            with Image.open(io.BytesIO(raw_bytes)) as img:
                fmt = (img.format or "").upper()
                width, height = img.size
        except (UnidentifiedImageError, OSError) as exc:
            raise ImageValidationError(
                "Uploaded file is not a valid or readable image."
            ) from exc

        if fmt not in ALLOWED_FORMATS:
            raise ImageValidationError(
                "Unsupported image format. Only PNG, JPEG, and WebP are allowed."
            )

        if width < 50 or height < 50:
            raise ImageValidationError(
                "Screenshot dimensions are too small (minimum 50x50 pixels)."
            )

        return ValidatedImage(
            content=raw_bytes,
            mime_type=ALLOWED_FORMATS[fmt],
            width=width,
            height=height,
        )