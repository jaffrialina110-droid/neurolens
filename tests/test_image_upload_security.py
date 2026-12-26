"""Tests for safe Cute Studio image upload validation."""

import io
import unittest

from PIL import Image, PngImagePlugin

from modules.image_upload_security import (
    MAX_IMAGE_UPLOAD_BYTES,
    load_safe_photo,
)


class Upload:
    def __init__(self, data):
        self._data = data
        self.size = len(data)

    def getvalue(self):
        return self._data


def image_bytes(image_format="PNG", size=(32, 24)):
    output = io.BytesIO()
    Image.new("RGB", size, "blue").save(output, format=image_format)
    return output.getvalue()


class SafePhotoUploadTests(unittest.TestCase):
    def test_accepts_supported_png_and_returns_rgb_copy(self):
        result = load_safe_photo(Upload(image_bytes()))
        self.assertEqual(result.mode, "RGB")
        self.assertEqual(result.size, (32, 24))

    def test_accepts_jpeg_and_webp(self):
        for image_format in ("JPEG", "WEBP"):
            with self.subTest(image_format=image_format):
                result = load_safe_photo(Upload(image_bytes(image_format)))
                self.assertEqual(result.mode, "RGB")

    def test_strips_untrusted_png_text_metadata(self):
        output = io.BytesIO()
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("Comment", "untrusted metadata")
        Image.new("RGB", (16, 16), "green").save(
            output, format="PNG", pnginfo=metadata
        )
        result = load_safe_photo(Upload(output.getvalue()))
        self.assertEqual(result.info, {})

    def test_rejects_empty_and_invalid_bytes(self):
        for data in (b"", b"not an image"):
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    load_safe_photo(Upload(data))

    def test_rejects_disallowed_gif_even_if_extension_is_changed(self):
        with self.assertRaises(ValueError):
            load_safe_photo(Upload(image_bytes("GIF")))

    def test_rejects_tiff_uploads(self):
        # Pillow's current ImageMath advisory is reachable through a crafted
        # TIFF plus ImageMath operations. NeuroLens accepts no TIFF uploads.
        with self.assertRaises(ValueError):
            load_safe_photo(Upload(image_bytes("TIFF")))

    def test_rejects_upload_over_byte_limit_before_decode(self):
        class Oversized:
            size = MAX_IMAGE_UPLOAD_BYTES + 1

            def getvalue(self):
                raise AssertionError("Oversized upload should be rejected before reading")

        with self.assertRaisesRegex(ValueError, "10 MB"):
            load_safe_photo(Oversized())

    def test_rejects_image_over_pixel_limit(self):
        data = image_bytes(size=(5000, 5000))
        self.assertLess(len(data), MAX_IMAGE_UPLOAD_BYTES)
        with self.assertRaisesRegex(ValueError, "20 megapixel"):
            load_safe_photo(Upload(data))


if __name__ == "__main__":
    unittest.main()
