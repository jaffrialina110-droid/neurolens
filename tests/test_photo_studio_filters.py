"""Regression tests for the NeuroLens Cute Studio image pipeline."""

import io
import unittest

from PIL import Image

from modules.modules.modules.modules.modules.modules.modules.modules import photo_studio


class CuteStudioFilterTests(unittest.TestCase):
    def test_all_filters_return_rgb_images_with_original_dimensions(self):
        source = Image.new("RGB", (48, 32), (90, 120, 150))

        for filter_name in photo_studio.FILTERS:
            with self.subTest(filter_name=filter_name):
                result = photo_studio.apply_filter(source, filter_name)
                self.assertEqual(result.mode, "RGB")
                self.assertEqual(result.size, source.size)

    def test_stickers_are_transparent_png_images(self):
        for sticker_name in ("Cat Ears", "Butterfly"):
            with self.subTest(sticker_name=sticker_name):
                sticker = photo_studio.create_sticker(sticker_name)
                self.assertEqual(sticker.mode, "RGBA")
                self.assertEqual(sticker.size, (600, 600))
                self.assertEqual(sticker.getpixel((0, 0))[3], 0)

    def test_png_export_is_decodable_and_preserves_size(self):
        source = Image.new("RGBA", (24, 18), (20, 40, 60, 128))
        encoded = photo_studio.to_png_bytes(source)

        with Image.open(io.BytesIO(encoded)) as decoded:
            self.assertEqual(decoded.format, "PNG")
            self.assertEqual(decoded.size, source.size)
            self.assertEqual(decoded.mode, "RGBA")


if __.path__ == "__main__":
    unittest.main()
