import json
import tempfile
import unittest
from pathlib import Path

from weread import KindleAPI


SAMPLE = """---
kindle-bookId: '11990'
kindle-title: 重启AI职业转型 (杨述)  (2026)
kindle-author: 杨述
---
# 重启AI职业转型
## Metadata
* Author: 杨述

## Highlights

他把资本主义描述为“创造性破坏的永恒风暴”。  ^ref-6302

---

老陈是作者认识的最好的程序员之一。  ^ref-61590
> Diyyh
fgghhh
是否在的生活

---
"""


class KindleAPITests(unittest.TestCase):
    def setUp(self):
        self.api = KindleAPI()

    def test_parse_kindle_markdown_returns_weread_compatible_records(self):
        with tempfile.TemporaryDirectory() as directory:
            filename = Path(directory) / "highlights.md"
            filename.write_text(SAMPLE, encoding="utf-8")

            records = self.api.parse_kindle_md(filename)

        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["book_id"], "11990")
        self.assertEqual(records[0]["book_title"], "重启AI职业转型")
        self.assertEqual(records[0]["chapter_title"], "default")
        self.assertEqual(
            records[0]["content"],
            "他把资本主义描述为“创造性破坏的永恒风暴”。  ^ref-6302",
        )
        self.assertEqual(records[0]["note"], [])
        self.assertEqual(records[0]["record_type"], "highlight")
        self.assertEqual(
            records[1]["note"], ["Diyyh", "fgghhh", "是否在的生活"]
        )
        self.assertEqual(records[0]["timestamp"], records[1]["timestamp"])
        self.assertRegex(
            records[0]["timestamp"],
            r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$",
        )

    def test_parse_kindle_markdown_requires_book_id(self):
        content = SAMPLE.replace("kindle-bookId: '11990'\n", "")
        with tempfile.TemporaryDirectory() as directory:
            filename = Path(directory) / "invalid.md"
            filename.write_text(content, encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "kindle-bookId"):
                self.api.parse_kindle_md(filename)

    def test_parse_multiple_files_preserves_input_order(self):
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first.md"
            second = Path(directory) / "second.md"
            first.write_text(SAMPLE, encoding="utf-8")
            second.write_text(SAMPLE.replace("'11990'", "'second'"), encoding="utf-8")

            records = self.api.parse_kindle_mds([first, second])

        self.assertEqual(
            [record["book_id"] for record in records],
            ["11990", "11990", "second", "second"],
        )

    def test_save_to_json_wraps_highlights_with_version_and_source(self):
        records = [{"content": "highlight", "source": "other"}]
        with tempfile.TemporaryDirectory() as directory:
            filename = Path(directory) / "highlights.json"
            self.api.save_to_json(records, filename)
            saved = json.loads(filename.read_text(encoding="utf-8"))

        self.assertEqual(
            saved,
            {
                "version": self.api.JSON_VERSION,
                "length": 1,
                "highlights": [{"content": "highlight", "source": "kindle"}],
            },
        )
        self.assertEqual(records[0]["source"], "other")


if __name__ == "__main__":
    unittest.main()
