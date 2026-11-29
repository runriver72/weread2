import json
import tempfile
import unittest
from pathlib import Path

from weread import LuaAPI


SAMPLE = r'''-- /mnt/us/mybooks/走出帝制：从晚清到民国的历史回望 (秦晖) (2015).sdr/metadata.epub.lua
return {
    ["annotations"] = {
        [1] = {
            ["chapter"] = "第十章 民族主义",
            ["datetime"] = "2026-11-04 21:07:04",
            ["note"] = "的确，看问题不能非黑即白",
            ["text"] = "晚清的“被动开放”之屈辱和不平等。",
        },
        [2] = {
            ["chapter"] = "第十一章 状态的终结",
            ["datetime"] = "2026-11-04 21:16:11",
            ["note"] = "第一行\
第二行",
            ["text"] = "第一段\
第二段",
        },
    },
}
'''


class LuaAPITests(unittest.TestCase):
    def setUp(self):
        self.api = LuaAPI()

    def test_parse_lua_file_extracts_annotations_and_decodes_line_continuations(self):
        with tempfile.TemporaryDirectory() as directory:
            filename = Path(directory) / "metadata.epub.lua"
            filename.write_text(SAMPLE, encoding="utf-8")

            records = self.api.parse_lua_file(filename)

        self.assertEqual(
            records,
            [
                {
                    "book_title": "走出帝制：从晚清到民国的历史回望 (秦晖) (2015)",
                    "chapter_title": "第十章 民族主义",
                    "timestamp": "2026-11-04 21:07:04",
                    "note": ["的确，看问题不能非黑即白"],
                    "content": "晚清的“被动开放”之屈辱和不平等。",
                },
                {
                    "book_title": "走出帝制：从晚清到民国的历史回望 (秦晖) (2015)",
                    "chapter_title": "第十一章 状态的终结",
                    "timestamp": "2026-11-04 21:16:11",
                    "note": ["第一行", "第二行"],
                    "content": "第一段\n第二段",
                },
            ],
        )

    def test_parse_lua_file_rejects_invalid_header(self):
        with tempfile.TemporaryDirectory() as directory:
            filename = Path(directory) / "invalid.lua"
            filename.write_text("return { ['annotations'] = {} }", encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "first-line format"):
                self.api.parse_lua_file(filename)

    def test_parse_lua_files_preserves_input_order(self):
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first.lua"
            second = Path(directory) / "second.lua"
            first.write_text(SAMPLE, encoding="utf-8")
            second.write_text(
                SAMPLE.replace("(2015).sdr", "(2016).sdr"), encoding="utf-8"
            )

            records = self.api.parse_lua_files([first, second])

        self.assertEqual(
            [record["book_title"] for record in records],
            [
                "走出帝制：从晚清到民国的历史回望 (秦晖) (2015)",
                "走出帝制：从晚清到民国的历史回望 (秦晖) (2015)",
                "走出帝制：从晚清到民国的历史回望 (秦晖) (2016)",
                "走出帝制：从晚清到民国的历史回望 (秦晖) (2016)",
            ],
        )

    def test_save_to_json_wraps_highlights_with_version_and_source(self):
        records = [{"content": "划线", "source": "other"}]
        with tempfile.TemporaryDirectory() as directory:
            filename = Path(directory) / "highlights.json"
            self.api.save_to_json(records, filename)
            saved = json.loads(filename.read_text(encoding="utf-8"))

        self.assertEqual(
            saved,
            {
                "version": self.api.JSON_VERSION,
                "length": 1,
                "highlights": [{"content": "划线", "source": "lua"}],
            },
        )
        self.assertEqual(records[0]["source"], "other")


if __name__ == "__main__":
    unittest.main()
