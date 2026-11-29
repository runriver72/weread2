"""Parse and export highlights from Kindle Markdown files."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Mapping, Union


class KindleAPI:
    """Parse Kindle highlight Markdown and export WeRead-compatible records."""

    JSON_VERSION = "1.0"

    @staticmethod
    def _front_matter(lines: list[str], filename: Union[str, Path]) -> tuple[str, int]:
        if not lines or lines[0].strip() != "---":
            raise ValueError(f"{filename} is missing YAML front matter.")

        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                front_matter = lines[1:index]
                for line in front_matter:
                    key, separator, value = line.partition(":")
                    if separator and key.strip() == "kindle-bookId":
                        book_id = value.strip().strip("'\"")
                        if book_id:
                            return book_id, index + 1
                        break
                raise ValueError(f"{filename} front matter must contain kindle-bookId.")

        raise ValueError(f"{filename} has an unterminated YAML front matter block.")

    @staticmethod
    def _split_records(lines: list[str]) -> list[list[str]]:
        records: list[list[str]] = []
        current: list[str] = []
        for line in lines:
            if line.strip() == "---" and current and not current[-1].strip():
                record = current[:-1]
                if any(part.strip() for part in record):
                    records.append(record)
                current = []
            else:
                current.append(line)

        if any(line.strip() for line in current):
            records.append(current)
        return records

    @staticmethod
    def _record_content_and_notes(lines: list[str]) -> tuple[str, list[str]]:
        lines = list(lines)
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()

        note_start = next(
            (index for index, line in enumerate(lines) if line.lstrip().startswith(">")),
            len(lines),
        )
        content = "\n".join(line.rstrip() for line in lines[:note_start]).strip()
        notes: list[str] = []
        for line in lines[note_start:]:
            note = re.sub(r"^\s*>\s?", "", line).strip()
            if note:
                notes.append(note)
        return content, notes

    def parse_kindle_md(self, filename: Union[str, Path]) -> list[dict[str, Any]]:
        """Parse highlights from one Kindle Markdown export."""
        print(f"...正在分析 {filename}...")
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        path = Path(filename)
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        book_id, content_start = self._front_matter(lines, path)

        highlights_start = next(
            (
                index
                for index in range(content_start, len(lines))
                if re.fullmatch(r"\s*##\s+Highlights\s*", lines[index])
            ),
            None,
        )
        if highlights_start is None:
            raise ValueError(f"{path} is missing the '## Highlights' section.")

        book_title = ""
        for line in lines[content_start:highlights_start]:
            match = re.match(r"^\s*#\s+(.+?)\s*#*\s*$", line)
            if match:
                book_title = match.group(1).strip()
                break

        section_lines: list[str] = []
        for line in lines[highlights_start + 1 :]:
            if re.match(r"^\s*##\s+", line):
                break
            section_lines.append(line)

        records: list[dict[str, Any]] = []
        for record_lines in self._split_records(section_lines):
            content, notes = self._record_content_and_notes(record_lines)
            if not content and not notes:
                continue
            records.append(
                {
                    "book_id": book_id,
                    "book_title": book_title,
                    "chapter_title": "default",
                    "content": content,
                    "timestamp": timestamp,
                    "note": notes,
                    "record_type": "highlight",
                }
            )
        print(f"...完成分析 {filename}，共提取 {len(records)} 条记录。")
        return records


    def parse_kindle_mds(
        self, filenames: Iterable[Union[str, Path]]
    ) -> list[dict[str, Any]]:
        """Parse highlights from multiple Kindle Markdown exports in order."""
        records: list[dict[str, Any]] = []
        for filename in filenames:
            records.extend(self.parse_kindle_md(filename))
        return records

    def save_to_json(
        self,
        highlights: Iterable[Mapping[str, Any]],
        filename: Union[str, Path],
    ) -> None:
        """Save highlights to a versioned JSON file, tagging each as Kindle-sourced."""
        records = [{**highlight, "source": "kindle"} for highlight in highlights]
        with Path(filename).open("w", encoding="utf-8") as output:
            json.dump(
                {
                    "version": self.JSON_VERSION,
                    "length": len(records),
                    "highlights": records,
                },
                output,
                ensure_ascii=False,
                indent=2,
            )
