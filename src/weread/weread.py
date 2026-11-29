"""Client for exporting a user's WeRead highlights and personal notes."""

from __future__ import annotations

import csv
import json
import os
import tempfile
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Union


class WeReadAPIError(RuntimeError):
    """Raised when a WeRead request fails or returns an invalid response."""


class WeReadAPI:
    """Fetch and export the authenticated user's WeRead data."""

    API_URL = "https://i.weread.qq.com/api/agent/gateway"
    SKILL_VERSION = "1.0.6"
    PAGE_SIZE = 100
    TIMEOUT = 30

    JSON_VERSION = "1.0"

    def __init__(self) -> None:
        self.api_key = os.environ.get("WEREAD_API_KEY")

    def _request(self, api_name: str, **params: Any) -> dict[str, Any]:
        if not self.api_key:
            raise WeReadAPIError(
                "WEREAD_API_KEY is not set. Set it to your WeRead API key before making requests."
            )
        try:
            self.api_key.encode("ascii")
        except UnicodeEncodeError as exc:
            raise WeReadAPIError(
                "WEREAD_API_KEY must contain only ASCII characters. "
                "Copy the actual API key, not a translated or placeholder value."
            ) from exc

        payload = {
            "api_name": api_name,
            **params,
            "skill_version": self.SKILL_VERSION,
        }
        request = urllib.request.Request(
            self.API_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.TIMEOUT) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise WeReadAPIError(
                f"WeRead API returned HTTP {exc.code}: {detail}"
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise WeReadAPIError(f"WeRead API request failed: {exc}") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WeReadAPIError("WeRead API returned invalid JSON.") from exc

        if not isinstance(result, dict):
            raise WeReadAPIError("WeRead API returned an unexpected response.")
        if "upgrade_info" in result:
            upgrade = result["upgrade_info"]
            message = upgrade.get("message", str(upgrade)) if isinstance(upgrade, dict) else str(upgrade)
            raise WeReadAPIError(f"WeRead skill upgrade required: {message}")
        errcode = result.get("errcode", 0)
        if errcode not in (0, "0", None):
            raise WeReadAPIError(
                f"WeRead API error {errcode}: {result.get('errmsg', result.get('message', 'unknown error'))}"
            )
        return result

    @staticmethod
    def _require_book_id(book_id: str) -> str:
        if not isinstance(book_id, str) or not book_id.strip():
            raise ValueError("book_id must be a non-empty string.")
        return book_id.strip()

    @staticmethod
    def _review_data(item: Mapping[str, Any]) -> dict[str, Any]:
        nested = item.get("review")
        return dict(nested) if isinstance(nested, Mapping) else dict(item)

    @staticmethod
    def _format_timestamp(value: Any) -> str:
        if value in (None, ""):
            return ""
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        if isinstance(value, str):
            try:
                parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                return value
            if parsed.tzinfo is not None:
                parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
            return parsed.strftime("%Y-%m-%d %H:%M:%S")
        return str(value)

    @staticmethod
    def _date_value(value: Union[date, datetime, str]) -> date:
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        return date.fromisoformat(value)

    @classmethod
    def _record_date(cls, value: Any) -> date | None:
        if value in (None, ""):
            return None
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value, timezone.utc).date()
        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
            except ValueError:
                try:
                    return date.fromisoformat(value)
                except ValueError:
                    return None
        return None

    @staticmethod
    def _chapter_title(chapters: Iterable[Mapping[str, Any]], chapter_uid: Any) -> str:
        if chapter_uid in (None, ""):
            return ""
        for chapter in chapters:
            if str(chapter.get("chapterUid")) == str(chapter_uid):
                return str(chapter.get("title", ""))
        return ""

    @staticmethod
    def _range_position(value: Any) -> tuple[int, int] | None:
        if value in (None, ""):
            return None
        parts = str(value).split("-", 1)
        try:
            start = int(parts[0])
            end = int(parts[1]) if len(parts) == 2 else start
        except ValueError:
            return None
        return start, end

    @staticmethod
    def _find_matching_highlight(
        review: Mapping[str, Any], highlights: list[dict[str, Any]]
    ) -> dict[str, Any] | None:
        review_range = review.get("range")
        review_chapter = review.get("chapterUid")
        abstract = review.get("abstract")

        if review_range not in (None, "") and review_chapter not in (None, ""):
            matches = [
                item
                for item in highlights
                if item.get("record_type") == "highlight"
                and item.get("_range") == str(review_range)
                and str(item.get("_chapter_uid")) == str(review_chapter)
            ]
            if len(matches) == 1:
                return matches[0]

        if abstract:
            matches = [
                item
                for item in highlights
                if item.get("record_type") == "highlight"
                and item.get("content") == abstract
                and (
                    review_chapter in (None, "")
                    or str(item.get("_chapter_uid")) == str(review_chapter)
                )
            ]
            if len(matches) == 1:
                return matches[0]
        return None

    def _fetch_reviews(self, book_id: str) -> list[dict[str, Any]]:
        reviews: list[dict[str, Any]] = []
        synckey = 0
        seen_cursors: set[int] = set()

        while True:
            response = self._request(
                "/review/list/mine",
                bookid=book_id,
                synckey=synckey,
                count=self.PAGE_SIZE,
            )
            page = response.get("reviews", [])
            if not isinstance(page, list):
                raise WeReadAPIError("WeRead API returned an invalid reviews list.")
            reviews.extend(
                self._review_data(item) for item in page if isinstance(item, Mapping)
            )
            if not response.get("hasMore"):
                return reviews

            next_cursor = response.get("synckey")
            if not isinstance(next_cursor, int) or next_cursor == synckey or next_cursor in seen_cursors:
                raise WeReadAPIError(
                    f"WeRead review pagination did not advance for book {book_id}."
                )
            seen_cursors.add(synckey)
            synckey = next_cursor

    def fetch_highlights(self, book_id: str) -> list[dict[str, Any]]:
        """Fetch personal highlights and notes, ordered by chapter and text position."""
        print(f"...开始导出书籍 {book_id} 的划线和评论...")
        book_id = self._require_book_id(book_id)
        response = self._request("/book/bookmarklist", bookId=book_id)
        updated = response.get("updated", [])
        book = response.get("book", {})
        if not isinstance(updated, list):
            raise WeReadAPIError("WeRead API returned invalid highlight data.")
        if not isinstance(book, Mapping):
            book = {}

        chapter_response = self._request("/book/chapterinfo", bookId=book_id)
        chapters = chapter_response.get("chapters", [])
        if not isinstance(chapters, list):
            raise WeReadAPIError("WeRead API returned invalid chapter data.")
        chapter_data = [chapter for chapter in chapters if isinstance(chapter, Mapping)]
        ordered_chapters = sorted(
            enumerate(chapter_data),
            key=lambda item: (
                not (
                    isinstance(item[1].get("chapterIdx"), (int, float))
                    and not isinstance(item[1].get("chapterIdx"), bool)
                ),
                item[1].get("chapterIdx")
                if isinstance(item[1].get("chapterIdx"), (int, float))
                and not isinstance(item[1].get("chapterIdx"), bool)
                else item[0],
                item[0],
            ),
        )
        chapter_order: dict[str, int] = {}
        chapter_title_order: dict[str, int] = {}
        for order, (_, chapter) in enumerate(ordered_chapters):
            chapter_uid = chapter.get("chapterUid")
            title = chapter.get("title")
            if chapter_uid not in (None, ""):
                chapter_order[str(chapter_uid)] = order
            if title not in (None, ""):
                chapter_title_order.setdefault(str(title), order)

        records: list[dict[str, Any]] = []
        by_bookmark_id: dict[str, dict[str, Any]] = {}
        for highlight in updated:
            if not isinstance(highlight, Mapping):
                continue
            bookmark_id = highlight.get("bookmarkId")
            if bookmark_id not in (None, "") and str(bookmark_id) in by_bookmark_id:
                continue
            record = {
                "book_id": book_id,
                "book_title": str(book.get("title", "")),
                "chapter_title": self._chapter_title(
                    chapter_data, highlight.get("chapterUid")
                ),
                "content": str(highlight.get("markText", "")),
                "timestamp": self._format_timestamp(highlight.get("createTime")),
                "note": [],
                "record_type": "highlight",
                "_range": str(highlight.get("range", "")),
                "_chapter_uid": highlight.get("chapterUid"),
            }
            if bookmark_id not in (None, ""):
                record["bookmark_id"] = str(bookmark_id)
                by_bookmark_id[str(bookmark_id)] = record
            records.append(record)

        for review in self._fetch_reviews(book_id):
            content = review.get("content")
            if content in (None, ""):
                continue
            match = self._find_matching_highlight(review, records)
            if match is not None:
                match["note"].append(str(content))
                continue

            records.append(
                {
                    "book_id": book_id,
                    "book_title": str(book.get("title", "")),
                    "chapter_title": str(
                        review.get("chapterName")
                        or self._chapter_title(chapter_data, review.get("chapterUid"))
                    ),
                    "content": str(review.get("abstract", "") or ""),
                    "timestamp": self._format_timestamp(review.get("createTime")),
                    "note": [str(content)],
                    "record_type": "review",
                    "review_id": str(review.get("reviewId", "")),
                    "_range": str(review.get("range", "")),
                    "_chapter_uid": review.get("chapterUid"),
                }
            )

        unknown_chapter_order: dict[tuple[str, str], int] = {}

        def record_sort_order(
            record: Mapping[str, Any],
        ) -> tuple[int, int, bool, int, int]:
            chapter_uid = record.get("_chapter_uid")
            title = str(record.get("chapter_title", ""))
            if chapter_uid not in (None, ""):
                rank = chapter_order.get(str(chapter_uid))
                if rank is not None:
                    chapter_rank = (0, rank)
                else:
                    rank = chapter_title_order.get(title)
                    if rank is not None:
                        chapter_rank = (0, rank)
                    else:
                        group = ("uid", str(chapter_uid))
                        if group not in unknown_chapter_order:
                            unknown_chapter_order[group] = len(unknown_chapter_order)
                        chapter_rank = (1, unknown_chapter_order[group])
            else:
                rank = chapter_title_order.get(title)
                if rank is not None:
                    chapter_rank = (0, rank)
                else:
                    group = ("title", title) if title else ("none", "")
                    if group not in unknown_chapter_order:
                        unknown_chapter_order[group] = len(unknown_chapter_order)
                    chapter_rank = (1, unknown_chapter_order[group])

            position = self._range_position(record.get("_range"))
            return (
                chapter_rank[0],
                chapter_rank[1],
                position is None,
                position[0] if position is not None else 0,
                position[1] if position is not None else 0,
            )

        records.sort(key=record_sort_order)
        for record in records:
            record.pop("_range", None)
            record.pop("_chapter_uid", None)

        print(f"...已导出书籍 {book_id} 的 {len(records)} 条划线和评论。")
        return records

    def fetch_highlights_by_ids(self, book_ids: Iterable[str]) -> list[dict[str, Any]]:
        """Fetch highlights for each supplied book ID (spelling retained for compatibility)."""
        records: list[dict[str, Any]] = []
        for book_id in book_ids:
            records.extend(self.fetch_highlights(book_id))
        return records

    def fetch_all_books(self, filename: Union[str, os.PathLike[str]]) -> list[dict[str, str]]:
        """Save shelf books and audiobooks by most recent reading time as a CSV."""
        response = self._request("/shelf/sync")
        books = response.get("books", [])
        albums = response.get("albums", [])
        if not isinstance(books, list) or not isinstance(albums, list):
            raise WeReadAPIError("WeRead API returned invalid shelf data.")

        result_with_read_time: list[tuple[float | None, dict[str, str]]] = []

        def read_time(value: Any) -> float | None:
            if isinstance(value, bool) or not isinstance(value, (int, float, str)):
                return None
            try:
                return float(value)
            except ValueError:
                return None

        for item in books:
            if isinstance(item, Mapping) and item.get("bookId"):
                result_with_read_time.append(
                    (
                        read_time(item.get("readUpdateTime")),
                        {"book_id": str(item["bookId"]), "title": str(item.get("title", ""))},
                    )
                )
        for item in albums:
            if not isinstance(item, Mapping):
                continue
            album_info = item.get("albumInfo")
            if isinstance(album_info, Mapping) and album_info.get("albumId"):
                album_info_extra = item.get("albumInfoExtra")
                read_update_time = (
                    album_info_extra.get("lectureReadUpdateTime")
                    if isinstance(album_info_extra, Mapping)
                    else None
                )
                result_with_read_time.append(
                    (
                        read_time(read_update_time),
                        {
                            "book_id": str(album_info["albumId"]),
                            "title": str(album_info.get("name", "")),
                        },
                    )
                )

        result_with_read_time.sort(
            key=lambda item: item[0] if item[0] is not None else float("-inf"),
            reverse=True,
        )
        result = [item for _, item in result_with_read_time]

        with Path(filename).open("w", encoding="utf-8-sig", newline="") as output:
            writer = csv.writer(output)
            for read_time, item in result_with_read_time:
                formatted_read_time = ""
                if read_time is not None:
                    formatted_read_time = self._format_timestamp(read_time)
                writer.writerow((item["title"], item["book_id"], formatted_read_time))
        return result

    def fetch_books_from_archive(self, archive_name: str) -> list[dict[str, str]]:
        """Return the books in a named shelf archive as book_id/title dictionaries."""
        if not isinstance(archive_name, str) or not archive_name.strip():
            raise ValueError("archive_name must be a non-empty string.")

        response = self._request("/shelf/sync")
        archives = response.get("archive", [])
        books = response.get("books", [])
        if not isinstance(archives, list) or not isinstance(books, list):
            raise WeReadAPIError("WeRead API returned invalid shelf data.")

        archive = next(
            (
                item
                for item in archives
                if isinstance(item, Mapping)
                and item.get("name") == archive_name.strip()
            ),
            None,
        )
        if archive is None:
            return []

        book_ids = archive.get("bookIds")
        if not isinstance(book_ids, list):
            raise WeReadAPIError("WeRead API returned an invalid archive book list.")

        shelf_titles = {
            str(item["bookId"]): str(item.get("title", ""))
            for item in books
            if isinstance(item, Mapping) and item.get("bookId") not in (None, "")
        }
        result: list[dict[str, str]] = []
        for value in book_ids:
            if value in (None, ""):
                raise WeReadAPIError("WeRead API returned an invalid book ID in archive.")
            book_id = str(value)
            title = shelf_titles.get(book_id, "")
            if not title:
                book_info = self._request("/book/info", bookId=book_id)
                title = book_info.get("title")
                if not isinstance(title, str) or not title:
                    raise WeReadAPIError(
                        f"WeRead API returned no title for archive book {book_id}."
                    )
            result.append({"book_id": book_id, "title": title})
        return result

    def fetch_all_archives(self) -> list[dict[str, Any]]:
        """Return all shelf archives with their names and book IDs."""
        response = self._request("/shelf/sync")
        archives = response.get("archive", [])
        if not isinstance(archives, list) or any(
            not isinstance(item, Mapping) for item in archives
        ):
            raise WeReadAPIError("WeRead API returned invalid shelf archive data.")
        return [dict(item) for item in archives]

    def filter_highlights_by_date(
        self,
        highlights: Iterable[dict[str, Any]],
        start_date: Union[date, datetime, str],
        end_date: Union[date, datetime, str],
    ) -> list[dict[str, Any]]:
        """Filter highlights and notes to include only those recorded within the specified date range (inclusive)."""
        start = self._date_value(start_date)
        end = self._date_value(end_date)
        if start > end:
            raise ValueError("start_date must be on or before end_date.")
        return [
            item
            for item in highlights
            if (record_date := self._record_date(item.get("timestamp"))) is not None
            and start <= record_date <= end
        ]

    def getAll_highlights(self) -> list[dict[str, Any]]:
        """Fetch highlights and notes for every book in the user's notebook list."""
        all_books: list[dict[str, Any]] = []
        last_sort: int | None = None
        seen_cursors: set[int] = set()
        while True:
            params: dict[str, Any] = {"count": self.PAGE_SIZE}
            if last_sort is not None:
                params["lastSort"] = last_sort
            response = self._request("/user/notebooks", **params)
            books = response.get("books", [])
            if not isinstance(books, list):
                raise WeReadAPIError("WeRead API returned an invalid notebooks list.")
            all_books.extend(item for item in books if isinstance(item, Mapping))
            if not response.get("hasMore"):
                break
            if not books or not isinstance(books[-1], Mapping):
                raise WeReadAPIError("WeRead notebook pagination returned no cursor item.")
            next_cursor = books[-1].get("sort")
            if not isinstance(next_cursor, int) or next_cursor in seen_cursors:
                raise WeReadAPIError("WeRead notebook pagination did not advance.")
            seen_cursors.add(next_cursor)
            last_sort = next_cursor

        book_ids = dict.fromkeys(
            str(item["bookId"])
            for item in all_books
            if item.get("bookId") not in (None, "")
        )
        result: list[dict[str, Any]] = []
        for book_id in book_ids:
            result.extend(self.fetch_highlights(book_id))
        return result

    def _get_notebook_state(self) -> dict[str, dict[str, int]]:
        """Fetch notebook metadata only, following the API's sort cursor."""
        books_by_id: dict[str, dict[str, int]] = {}
        last_sort: int | None = None
        seen_cursors: set[int] = set()

        while True:
            params: dict[str, int] = {"count": self.PAGE_SIZE}
            if last_sort is not None:
                params["lastSort"] = last_sort
            response = self._request("/user/notebooks", **params)
            books = response.get("books", [])
            if not isinstance(books, list):
                raise WeReadAPIError("WeRead API returned an invalid notebooks list.")

            for book in books:
                if not isinstance(book, Mapping):
                    raise WeReadAPIError(
                        "WeRead API returned an invalid notebook book entry."
                    )
                book_id = book.get("bookId")
                sort = book.get("sort")
                if (
                    book_id in (None, "")
                    or not isinstance(sort, int)
                    or isinstance(sort, bool)
                ):
                    raise WeReadAPIError(
                        "WeRead notebook entry is missing a valid bookId or sort."
                    )
                book_state = {"sort": sort}
                for field in ("noteCount", "reviewCount", "bookmarkCount"):
                    count = book.get(field)
                    if not isinstance(count, int) or isinstance(count, bool):
                        raise WeReadAPIError(
                            f"WeRead notebook entry is missing a valid {field}."
                        )
                    book_state[field] = count
                books_by_id[str(book_id)] = book_state

            if not response.get("hasMore"):
                return books_by_id
            if not books or not isinstance(books[-1], Mapping):
                raise WeReadAPIError(
                    "WeRead notebook pagination returned no cursor item."
                )
            next_cursor = books[-1].get("sort")
            if (
                not isinstance(next_cursor, int)
                or isinstance(next_cursor, bool)
                or next_cursor in seen_cursors
            ):
                raise WeReadAPIError("WeRead notebook pagination did not advance.")
            seen_cursors.add(next_cursor)
            last_sort = next_cursor

    @staticmethod
    def _write_file_atomically(
        filename: Path, writer: Callable[[Path], None]
    ) -> None:
        """Write a file beside its destination and replace it only after success."""
        filename.parent.mkdir(parents=True, exist_ok=True)
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=filename.parent,
                prefix=f".{filename.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_path = Path(temporary_file.name)
            writer(temporary_path)
            temporary_path.replace(filename)
            temporary_path = None
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    def export_incremental_highlights(
        self,
        filename: Union[str, os.PathLike[str]],
        state_filename: Union[str, os.PathLike[str]],
    ) -> int:
        """Update a JSON export by fetching only new or changed books."""
        output_path = Path(filename)
        state_path = Path(state_filename)
        if output_path.resolve() == state_path.resolve():
            raise ValueError(
                "The highlights file and incremental state file must be different."
            )

        previous_books: dict[str, dict[str, int]] | None = None
        if state_path.exists():
            with state_path.open("r", encoding="utf-8") as state_file:
                state = json.load(state_file)
            if (
                not isinstance(state, dict)
                or state.get("version") != 1
                or not isinstance(state.get("books"), dict)
                or any(
                    not isinstance(book_id, str)
                    or not isinstance(book_state, dict)
                    or set(book_state)
                    != {"sort", "noteCount", "reviewCount", "bookmarkCount"}
                    or any(
                        not isinstance(value, int) or isinstance(value, bool)
                        for value in book_state.values()
                    )
                    for book_id, book_state in state["books"].items()
                )
            ):
                raise ValueError(f"Invalid incremental sync state file: {state_path}")
            previous_books = state["books"]

        if not output_path.exists():
            previous_books = None

        current_books = self._get_notebook_state()
        changed_book_ids = [
            book_id
            for book_id, book_state in current_books.items()
            if previous_books is None or previous_books.get(book_id) != book_state
        ]

        existing = self.load_from_json(output_path) if output_path.exists() else []
        changed_ids = set(changed_book_ids)
        # Keep records for unchanged and no-longer-listed books; replace changed books.
        merged = [
            record
            for record in existing
            if str(record.get("book_id", "")) not in changed_ids
        ]
        if changed_book_ids:
            merged.extend(self.fetch_highlights_by_ids(changed_book_ids))

        if changed_book_ids or not output_path.exists():
            self._write_file_atomically(
                output_path,
                lambda temporary_path: self.save_to_json(merged, temporary_path),
            )

        state_data = {"version": 1, "books": current_books}

        def write_state(temporary_path: Path) -> None:
            with temporary_path.open("w", encoding="utf-8") as state_file:
                json.dump(state_data, state_file, ensure_ascii=False, indent=2)

        self._write_file_atomically(state_path, write_state)
        print(
            f"已同步 {len(changed_book_ids)} 本有更新的书籍，"
            f"共保存 {len(merged)} 条划线和评论到 {output_path}"
        )
        return len(merged)


    def get_book_id_by_title(self, title: str) -> str | None:
        """Return the exact-title book ID from WeRead search results, if found."""
        if not isinstance(title, str) or not title.strip():
            raise ValueError("title must be a non-empty string.")

        response = self._request("/store/search", keyword=title.strip(), scope=10)
        results = response.get("results", [])
        if not isinstance(results, list):
            raise WeReadAPIError("WeRead API returned invalid book search results.")

        for group in results:
            if not isinstance(group, Mapping):
                continue
            books = group.get("books", [])
            if not isinstance(books, list):
                continue
            for item in books:
                if not isinstance(item, Mapping):
                    continue
                book_info = item.get("bookInfo")
                if (
                    isinstance(book_info, Mapping)
                    and book_info.get("title") == title.strip()
                    and book_info.get("bookId") not in (None, "")
                ):
                    return str(book_info["bookId"])
        return None


    def save_to_json(
        self,
        highlights: list[dict[str, Any]],
        filename: Union[str, os.PathLike[str]],
    ) -> None:
        """Save highlights and notes to a versioned JSON file."""
        records = [{**highlight, "source": "weread"} for highlight in highlights]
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

    def load_from_json(
        self,
        filename: Union[str, os.PathLike[str]],
        version: str | None = None,
    ) -> list[dict[str, Any]]:
        """Load highlights and notes from a versioned JSON file."""
        if version is not None and version != self.JSON_VERSION:
            raise ValueError(f"Unsupported JSON version: {version}.")

        with Path(filename).open("r", encoding="utf-8") as source:
            data = json.load(source)
        if not isinstance(data, dict):
            raise ValueError("The JSON file must contain a versioned highlights object.")
        file_version = data.get("version")
        if file_version != self.JSON_VERSION:
            raise ValueError(f"Unsupported JSON version: {file_version}.")
        highlights = data.get("highlights")
        if not isinstance(highlights, list) or any(
            not isinstance(item, dict) for item in highlights
        ):
            raise ValueError("The JSON file must contain a list of highlight objects.")
        return highlights


    def export_to_md(
        self,
        highlights: Iterable[Mapping[str, Any]],
        filename: Union[str, os.PathLike[str]],
    ) -> None:
        """Export highlights and notes to a Markdown file with book and chapter headings."""
        with Path(filename).open("a", encoding="utf-8") as output:
            output.write("\n# 微信读书划线与笔记\n\n")
            current_book: str | None = None
            current_chapter: str | None = None
            for item in highlights:
                title = str(item.get("book_title") or "未命名书籍")
                if title != current_book:
                    book_id = str(item.get("book_id") or "无ID")
                    output.write(f"## {title}({book_id}) \n\n")
                    current_book = title
                chapter_title = str(item.get("chapter_title") or "未标注章节")
                if chapter_title != current_chapter:
                    output.write(f"### {chapter_title}\n\n")
                    current_chapter = chapter_title
                kind = "点评" if item.get("record_type") == "review" else "划线"
                output.write(f"**划线：** {item.get('content', '')}<BR>\n")
                # if item.get("timestamp"):
                #     output.write(f"- 时间：{item['timestamp']}\n")
                for note in item.get("note", []):
                    output.write(f"**评论：** {note}<BR>\n")
                output.write("<BR>\n")

    def migrate_legacy_json(
        self,
        filename: Union[str, os.PathLike[str]],
        output_filename: Union[str, os.PathLike[str]],
    ) -> None:
        """Convert a legacy JSON array to a versioned file without changing the source."""
        source_path = Path(filename)
        output_path = Path(output_filename)
        if source_path.resolve() == output_path.resolve():
            raise ValueError("The output file must be different from the legacy JSON file.")

        with source_path.open("r", encoding="utf-8") as source:
            highlights = json.load(source)
        if not isinstance(highlights, list) or any(
            not isinstance(item, dict) for item in highlights
        ):
            raise ValueError(
                "The legacy JSON file must contain a list of highlight objects."
            )

        with output_path.open("w", encoding="utf-8") as output:
            json.dump(
                {
                    "version": self.JSON_VERSION,
                    "length": len(highlights),
                    "highlights": highlights,
                },
                output,
                ensure_ascii=False,
                indent=2,
            )