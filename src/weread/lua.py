"""Parse and export highlights from KOReader Lua metadata files."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable, Mapping, Union


_HEADER_PATTERN = re.compile(
    r"^--\s+/.*/([^/\r\n]+)\.sdr/metadata\.epub\.lua\s*$"
)
_ANNOTATIONS_PATTERN = re.compile(
    r'\[\s*["\']annotations["\']\s*\]\s*=\s*\{'
)
_ENTRY_PATTERN = re.compile(r"\[\s*\d+\s*\]\s*=\s*\{")
_FIELD_PATTERN = re.compile(
    r'\[\s*["\'](chapter|datetime|note|text)["\']\s*\]\s*='
)


class LuaAPI:
    """Parse KOReader Lua annotations and export WeRead-compatible records."""

    JSON_VERSION = "1.0"

    @staticmethod
    def _matching_brace(source: str, opening: int, filename: Union[str, Path]) -> int:
        depth = 0
        quote = ""
        escaped = False
        line_comment = False

        for index in range(opening, len(source)):
            char = source[index]
            if line_comment:
                if char in "\r\n":
                    line_comment = False
                continue
            if quote:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote:
                    quote = None
                continue
            if char in "\"'":
                quote = char
            elif source.startswith("--", index):
                line_comment = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return index

        raise ValueError(f"{filename} contains an unterminated Lua table.")

    @classmethod
    def _annotation_entries(
        cls, source: str, filename: Union[str, Path]
    ) -> list[str]:
        annotations_match = _ANNOTATIONS_PATTERN.search(source)
        if annotations_match is None:
            raise ValueError(f"{filename} is missing the 'annotations' table.")

        opening = annotations_match.end() - 1
        closing = cls._matching_brace(source, opening, filename)
        entries: list[str] = []
        cursor = opening + 1

        while cursor < closing:
            while cursor < closing and (source[cursor].isspace() or source[cursor] == ","):
                cursor += 1
            if cursor == closing:
                break

            entry_match = _ENTRY_PATTERN.match(source, cursor)
            if entry_match is None:
                raise ValueError(
                    f"{filename} contains an invalid entry in the 'annotations' table."
                )
            entry_opening = entry_match.end() - 1
            entry_closing = cls._matching_brace(source, entry_opening, filename)
            if entry_closing > closing:
                raise ValueError(
                    f"{filename} contains an unterminated entry in the 'annotations' table."
                )
            entries.append(source[entry_opening : entry_closing + 1])
            cursor = entry_closing + 1

        return entries

    @staticmethod
    def _lua_string(source: str, start: int, filename: Union[str, Path]) -> tuple[str, int]:
        quote = source[start]
        result: list[str] = []
        index = start + 1
        escapes = {
            "a": "\a",
            "b": "\b",
            "f": "\f",
            "n": "\n",
            "r": "\r",
            "t": "\t",
            "v": "\v",
            "\\": "\\",
            '"': '"',
            "'": "'",
        }

        while index < len(source):
            char = source[index]
            if char == quote:
                return "".join(result), index + 1
            if char != "\\":
                result.append(char)
                index += 1
                continue

            index += 1
            if index >= len(source):
                break
            escaped = source[index]
            if escaped in "\r\n":
                if escaped == "\r" and index + 1 < len(source) and source[index + 1] == "\n":
                    index += 1
                result.append("\n")
                index += 1
            elif escaped in escapes:
                result.append(escapes[escaped])
                index += 1
            elif escaped == "z":
                index += 1
                while index < len(source) and source[index].isspace():
                    index += 1
            elif escaped == "x" and index + 2 < len(source):
                digits = source[index + 1 : index + 3]
                try:
                    result.append(chr(int(digits, 16)))
                except ValueError as exc:
                    raise ValueError(f"{filename} contains an invalid Lua string escape.") from exc
                index += 3
            elif escaped.isdigit():
                end = index
                while end < len(source) and end < index + 3 and source[end].isdigit():
                    end += 1
                try:
                    result.append(chr(int(source[index:end], 10)))
                except (ValueError, OverflowError) as exc:
                    raise ValueError(
                        f"{filename} contains an invalid Lua string escape."
                    ) from exc
                index = end
            elif escaped == "u" and index + 1 < len(source) and source[index + 1] == "{":
                end = source.find("}", index + 2)
                if end == -1:
                    raise ValueError(f"{filename} contains an invalid Lua Unicode escape.")
                try:
                    result.append(chr(int(source[index + 2 : end], 16)))
                except (ValueError, OverflowError) as exc:
                    raise ValueError(f"{filename} contains an invalid Lua Unicode escape.") from exc
                index = end + 1
            else:
                raise ValueError(f"{filename} contains an unsupported Lua string escape.")

        raise ValueError(f"{filename} contains an unterminated Lua string.")

    @classmethod
    def _entry_fields(
        cls, entry: str, filename: Union[str, Path]
    ) -> dict[str, str]:
        fields: dict[str, str] = {}
        cursor = 0
        while cursor < len(entry):
            if entry.startswith("--", cursor):
                comment_end = entry.find("\n", cursor)
                cursor = len(entry) if comment_end == -1 else comment_end + 1
                continue
            if entry[cursor] in "\"'":
                _, cursor = cls._lua_string(entry, cursor, filename)
                continue

            match = _FIELD_PATTERN.match(entry, cursor)
            if match is None:
                cursor += 1
                continue
            value_start = match.end()
            while value_start < len(entry) and entry[value_start].isspace():
                value_start += 1
            if value_start >= len(entry) or entry[value_start] not in "\"'":
                raise ValueError(
                    f"{filename} contains a non-string '{match.group(1)}' annotation."
                )
            value, cursor = cls._lua_string(entry, value_start, filename)
            fields[match.group(1)] = value
        return fields

    def parse_lua_file(self, filename: Union[str, Path]) -> list[dict[str, Any]]:
        """Parse highlights and notes from one KOReader Lua metadata file."""
        print(f"...正在分析 {filename}...")
        path = Path(filename)
        source = path.read_text(encoding="utf-8-sig")
        first_line = source.partition("\n")[0].rstrip("\r")
        header_match = _HEADER_PATTERN.fullmatch(first_line)
        if header_match is None:
            raise ValueError(
                f"{path} has an invalid first-line format; expected "
                "'-- /.../<book title>.sdr/metadata.epub.lua'."
            )
        book_title = header_match.group(1)

        records: list[dict[str, Any]] = []
        for entry in self._annotation_entries(source, path):
            fields = self._entry_fields(entry, path)
            note = fields.get("note", "")
            records.append(
                {
                    "book_title": book_title,
                    "chapter_title": fields.get("chapter", ""),
                    "timestamp": fields.get("datetime", ""),
                    "note": note.splitlines() if note else [],
                    "content": fields.get("text", ""),
                }
            )
        print(f"...完成分析 {filename}，共提取 {len(records)} 条记录。")
        return records

    def parse_lua_files(
        self, filenames: Iterable[Union[str, Path]]
    ) -> list[dict[str, Any]]:
        """Parse Lua metadata files in the supplied order."""
        records: list[dict[str, Any]] = []
        for filename in filenames:
            records.extend(self.parse_lua_file(filename))
        return records

    def save_to_json(
        self,
        highlights: Iterable[Mapping[str, Any]],
        filename: Union[str, Path],
    ) -> None:
        """Save highlights to a versioned JSON file, tagging each as Lua-sourced."""
        records = [{**highlight, "source": "lua"} for highlight in highlights]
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
