"""Strict validation for untrusted image uploads used by Cute Studio."""

from io import BytesIO
import warnings

from PIL import Image, ImageOps


MAX_IMAGE_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
ALLOWED_IMAGE_FORMATS = ("JPEG", "PNG", "WEBP")


def load_safe_photo(uploaded):
    """Validate and decode one bounded JPEG/PNG/WebP upload.

    Returns a fresh RGB image without carrying user metadata into the output.
    Raises ValueError for invalid, oversized, or unsupported uploads.
    """
    size = getattr(uploaded, "size", None)
    if size is not None and size > MAX_IMAGE_UPLOAD_BYTES:
        raise ValueError("Image upload exceeds the 10 MB limit.")

    data = uploaded.getvalue()
    if not isinstance(data, bytes) or not data:
        raise ValueError("The uploaded image is empty or invalid.")
    if len(data) > MAX_IMAGE_UPLOAD_BYTES:
        raise ValueError("Image upload exceeds the 10 MB limit.")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data), formats=ALLOWED_IMAGE_FORMATS) as probe:
                if probe.width <= 0 or probe.height <= 0:
                    raise ValueError("Image dimensions are invalid.")
                if probe.width * probe.height > MAX_IMAGE_PIXELS:
                    raise ValueError("Image dimensions exceed the 20 megapixel limit.")
                probe.verify()

            with Image.open(BytesIO(data), formats=ALLOWED_IMAGE_FORMATS) as source:
                if source.width * source.height > MAX_IMAGE_PIXELS:
                    raise ValueError("Image dimensions exceed the 20 megapixel limit.")
                source.load()
                oriented = ImageOps.exif_transpose(source)
                clean = Image.new("RGB", oriented.size)
                clean.paste(oriented.convert("RGB"))
                return clean
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("The file is not a supported, safe image.") from exc
