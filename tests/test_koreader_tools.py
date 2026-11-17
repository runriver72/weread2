import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

from koreader import ToolsAPI


class ToolsAPITests(unittest.TestCase):
    def test_remove_background_v3_uses_model_and_saves_transparent_png(self):
        with tempfile.TemporaryDirectory() as directory:
            input_path = Path(directory) / "subject.jpg"
            Image.new("RGB", (4, 4), (20, 40, 220)).save(input_path)
            processed = Image.new("RGBA", (4, 4), (20, 40, 220, 0))
            rembg_module = types.ModuleType("rembg")
            rembg_module.remove = Mock(return_value=processed)

            with patch.dict(sys.modules, {"rembg": rembg_module}):
                output_path = Path(
                    ToolsAPI.remove_background_v3(str(input_path))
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
