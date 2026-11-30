import sys
import sqlite3
import tempfile
import types
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

from koreader import ToolsAPI


class ToolsAPITests(unittest.TestCase):
    def test_print_unsynced_records_reads_all_supported_tables(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "state.sqlite"
            with closing(sqlite3.connect(database)) as connection:
                connection.executescript(
                    """
                    CREATE TABLE annotations (
                        REMOTE_ID TEXT,
                        DELETED INTEGER,
                        BOOK_ID TEXT,
                        DATA TEXT
                    );
                    CREATE TABLE reviews (
                        REMOTE_ID TEXT,
                        DELETED INTEGER,
                        BOOK_ID TEXT,
                        DATA TEXT
                    );
                    CREATE TABLE outbox (
                        STATE TEXT,
                        DATA TEXT
                    );
                    CREATE TABLE positions (
                        BOOK_ID TEXT,
                        SLOT TEXT,
                        DATA TEXT
                    );
                    INSERT INTO annotations VALUES (NULL, 0, 'book-a', 'line-a');
                    INSERT INTO annotations VALUES ('remote-a', 0, 'book-b', 'line-b');
                    INSERT INTO reviews VALUES (NULL, 0, 'book-c', 'review-c');
                    INSERT INTO outbox VALUES ('pending', 'outbox-data');
                    INSERT INTO outbox VALUES ('confirmed', 'confirmed-data');
                    INSERT INTO positions VALUES (
                        'book-d', 'slot-d',
                        '{"mapping":"local-only","xp":"local-xp"}'
                    );
                    INSERT INTO positions VALUES (
                        'book-e', 'slot-e',
                        '{"mapping":"synced","xp":"synced-xp"}'
                    );
                    """
                )

            with patch("builtins.print") as print_mock:
                counts = ToolsAPI.print_unsynced_records(database)

        printed = "\n".join(str(call.args[0]) for call in print_mock.call_args_list)
        self.assertEqual(
            counts,
            {"annotations": 1, "reviews": 1, "outbox": 1, "positions": 1},
        )
        self.assertIn("发现annotations表中未同步的划线和评论记录：", printed)
        self.assertIn("BOOK_ID: book-a", printed)
        self.assertIn("DATA: line-a", printed)
        self.assertIn("发现reviews表中未同步的划线和评论记录：", printed)
        self.assertIn("发现outbox表中未同步的划线和评论记录：", printed)
        self.assertIn("DATA: outbox-data", printed)
        self.assertIn("发现positions表中未同步的划线和评论记录：", printed)
        self.assertIn("SLOT: slot-d", printed)
        self.assertNotIn("confirmed-data", printed)
        self.assertNotIn("synced-xp", printed)

    def test_resize_image_keeps_aspect_ratio_without_overwriting_file(self):
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "photo.jpg"
            Image.new("RGB", (400, 200), (20, 40, 220)).save(input_path)

            output_path = Path(
                ToolsAPI.resize_image(input_path, 100)
            )

            with Image.open(output_path) as output_image:
                size = output_image.size
            with Image.open(input_path) as original_image:
                original_size = original_image.size

        self.assertEqual(output_path.name, "photo_resized.jpg")
        self.assertEqual(size, (100, 50))
        self.assertEqual(original_size, (400, 200))

    def test_remove_color_background_makes_matching_rgb_transparent(self):
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "image.png"
            image = Image.new("RGB", (2, 1))
            image.putdata([(255, 0, 0), (0, 0, 255)])
            image.save(input_path)

            output_path = Path(
                ToolsAPI.remove_color_background(input_path, 255, 0, 0)
            )

            with Image.open(output_path) as output_image:
                result = np.array(output_image.convert("RGBA"))

        self.assertEqual(output_path.name, "image_transparent.png")
        self.assertEqual(result[0, 0, 3], 0)
        self.assertEqual(tuple(result[0, 1]), (0, 0, 255, 255))

    def test_remove_background_v3_uses_model_and_saves_transparent_png(self):
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "subject.jpg"
            Image.new("RGB", (4, 4), (20, 40, 220)).save(input_path)
            processed = Image.new("RGBA", (4, 4), (20, 40, 220, 0))
            rembg_module = types.ModuleType("rembg")
            rembg_module.remove = Mock(return_value=processed)

            with patch.dict(sys.modules, {"rembg": rembg_module}):
                output_path = Path(
                    ToolsAPI.remove_background_v3(input_path)
                )

            with Image.open(output_path) as output_image:
                result = np.array(output_image.convert("RGBA"))

        self.assertEqual(output_path.name, "subject_rembg.png")
        self.assertTrue(np.all(result[:, :, 3] == 0))
        rembg_module.remove.assert_called_once()

    def test_remove_background_v2_keeps_foreground_and_softens_edges(self):
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "subject.png"
            pixels = np.full((160, 160, 3), 255, dtype=np.uint8)
            pixels[35:125, 35:125] = (20, 40, 220)
            Image.fromarray(pixels).save(input_path)

            output_path = Path(ToolsAPI.remove_background_v2(str(input_path)))

            with Image.open(output_path) as output_image:
                result = np.array(output_image.convert("RGBA"))

        self.assertEqual(output_path.name, "subject_grabcut_v2.png")
        self.assertEqual(result[80, 80, 3], 255)
        self.assertEqual(result[5, 5, 3], 0)
        self.assertTrue(np.any((result[:, :, 3] > 0) & (result[:, :, 3] < 255)))


if __name__ == "__main__":
    unittest.main()
