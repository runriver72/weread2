import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from weread import WeReadAPI, WeReadAPIError


class WeReadAPITests(unittest.TestCase):
    def setUp(self):
        self.api = WeReadAPI()

    def test_fetch_highlights_merges_comments_and_keeps_unmatched_reviews(self):
        responses = [
            {
                "book": {"title": "示例书"},
                "chapters": [{"chapterUid": 7, "title": "第一章"}],
                "updated": [
                    {
                        "bookmarkId": "mark-1",
                        "chapterUid": 7,
                        "range": "12-20",
                        "markText": "被划线的原文",
                        "createTime": 1_700_000_000,
                    },
                    {
                        "bookmarkId": "mark-1",
                        "chapterUid": 7,
                        "range": "12-20",
                        "markText": "重复返回的划线",
                    },
                ],
            },
            {
                "reviews": [
                    {
                        "review": {
                            "reviewId": "note-1",
                            "content": "评论一",
                            "abstract": "被划线的原文",
                            "range": "12-20",
                            "chapterUid": 7,
                            "createTime": 1_700_000_001,
                        }
                    },
                    {
                        "review": {
                            "reviewId": "note-2",
                            "content": "评论二",
                            "range": "12-20",
                            "chapterUid": 7,
                        }
                    },
                ],
                "hasMore": 1,
                "synckey": 42,
            },
            {
                "reviews": [
                    {
                        "review": {
                            "reviewId": "review-1",
                            "content": "整本书的点评",
                            "createTime": 1_700_000_002,
                        }
                    }
                ],
                "hasMore": 0,
            },
        ]
        with patch.object(self.api, "_request", side_effect=responses) as request:
            result = self.api.fetch_highlights("book-1")

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["content"], "被划线的原文")
        self.assertEqual(result[0]["note"], ["评论一", "评论二"])
        self.assertEqual(result[0]["chapter_title"], "第一章")
        self.assertEqual(result[0]["record_type"], "highlight")
        self.assertEqual(result[1]["record_type"], "review")
        self.assertEqual(result[1]["note"], ["整本书的点评"])
        self.assertEqual(request.call_args_list[1].kwargs["synckey"], 0)
        self.assertEqual(request.call_args_list[2].kwargs["synckey"], 42)

    def test_fetch_highlights_groups_chapters_then_sorts_by_range(self):
        responses = [
            {
                "book": {"title": "示例书"},
                "chapters": [
                    {"chapterUid": 11, "chapterIdx": 2, "title": "第一章"},
                    {"chapterUid": 22, "chapterIdx": 1, "title": "第二章"},
                ],
                "updated": [
                    {
                        "bookmarkId": "late",
                        "chapterUid": 11,
                        "range": "30-40",
                        "markText": "第一章后段",
                    },
                    {
                        "bookmarkId": "other-chapter",
                        "chapterUid": 22,
                        "range": "2-8",
                        "markText": "第二章开头",
                    },
                    {
                        "bookmarkId": "early",
                        "chapterUid": 11,
                        "range": "10-20",
                        "markText": "第一章开头",
                    },
                ],
            },
            {
                "reviews": [
                    {
                        "review": {
                            "reviewId": "between",
                            "content": "第一章中段点评",
                            "abstract": "not an existing highlight",
                            "chapterUid": 11,
                            "chapterName": "第一章",
                            "range": "25-27",
                        }
                    },
                    {
                        "review": {
                            "reviewId": "chapter-review",
                            "content": "第一章点评",
                            "chapterUid": 11,
                            "chapterName": "第一章",
                        }
                    },
                    {
                        "review": {
                            "reviewId": "book-review",
                            "content": "整本书点评",
                        }
                    },
                ],
                "hasMore": 0,
            },
        ]
        with patch.object(self.api, "_request", side_effect=responses):
            result = self.api.fetch_highlights("book-1")

        self.assertEqual(
            [item["content"] for item in result],
            [
                "第一章开头",
                "not an existing highlight",
                "第一章后段",
                "",
                "第二章开头",
                "",
            ],
        )
        self.assertEqual(result[1]["note"], ["第一章中段点评"])
        self.assertEqual(result[3]["chapter_title"], "第一章")
        self.assertEqual(result[5]["note"], ["整本书点评"])

    def test_fetch_highlights_groups_chapter_titles_then_sorts_by_range(self):
        chapter_title = "重复标题章节"
        responses = [
            {
                "book": {"title": "示例书"},
                "chapters": [
                    {"chapterUid": 44, "chapterIdx": 0, "title": ""},
                    {"chapterUid": 11, "chapterIdx": 3, "title": chapter_title},
                    {"chapterUid": 22, "chapterIdx": 0, "title": "下一章"},
                    {"chapterUid": 33, "chapterIdx": 4, "title": chapter_title},
                ],
                "updated": [],
            },
            {
                "reviews": [
                    {
                        "review": {
                            "reviewId": "first",
                            "content": "同名章节评论一",
                            "chapterUid": 11,
                            "chapterName": chapter_title,
                            "range": "20-30",
                        }
                    },
                    {
                        "review": {
                            "reviewId": "middle",
                            "content": "下一章评论",
                            "chapterUid": 22,
                            "chapterName": "下一章",
                            "range": "1-5",
                        }
                    },
                    {
                        "review": {
                            "reviewId": "untitled-late",
                            "content": "无章节标题评论二",
                            "chapterUid": 44,
                            "chapterName": "",
                            "range": "20-30",
                        }
                    },
                    {
                        "review": {
                            "reviewId": "untitled-early",
                            "content": "无章节标题评论一",
                            "chapterUid": 55,
                            "chapterName": "",
                            "range": "5-10",
                        }
                    },
                    {
                        "review": {
                            "reviewId": "second",
                            "content": "同名章节评论二",
                            "chapterUid": 33,
                            "chapterName": chapter_title,
                            "range": "5-10",
                        }
                    },
                ],
                "hasMore": 0,
            },
        ]
        with patch.object(self.api, "_request", side_effect=responses):
            result = self.api.fetch_highlights("book-1")

        self.assertEqual(len(result), 5)
        self.assertEqual(
            [item["note"][0] for item in result],
            [
                "同名章节评论二",
                "同名章节评论一",
                "下一章评论",
                "无章节标题评论一",
                "无章节标题评论二",
            ],
        )
        self.assertEqual(
            [item["chapter_title"] for item in result],
            [chapter_title, chapter_title, "下一章", "", ""],
        )

    def test_fetch_highlights_does_not_merge_reviews_into_other_reviews(self):
        responses = [
            {
                "chapters": [{"chapterUid": 7, "chapterIdx": 1, "title": "第一章"}],
                "updated": [],
            },
            {
                "reviews": [
                    {
                        "review": {
                            "reviewId": "review-1",
                            "content": "评论一",
                            "abstract": "相同摘要",
                            "range": "12-20",
                            "chapterUid": 7,
                            "chapterName": "第一章",
                        }
                    },
                    {
                        "review": {
                            "reviewId": "review-2",
                            "content": "评论二",
                            "abstract": "相同摘要",
                            "range": "12-20",
                            "chapterUid": 7,
                            "chapterName": "第一章",
                        }
                    },
                ],
                "hasMore": 0,
            },
        ]
        with patch.object(self.api, "_request", side_effect=responses):
            result = self.api.fetch_highlights("book-1")

        self.assertEqual(len(result), 2)
        self.assertEqual([item["note"] for item in result], [["评论一"], ["评论二"]])
        self.assertEqual([item["review_id"] for item in result], ["review-1", "review-2"])

    def test_fetch_highlights_rejects_empty_id(self):
        with self.assertRaises(ValueError):
            self.api.fetch_highlights("")

    def test_get_book_id_by_title_returns_exact_search_match(self):
        response = {
            "results": [
                {
                    "title": "电子书",
                    "books": [
                        {"bookInfo": {"title": "三体（全集）", "bookId": "other-book"}},
                        {"bookInfo": {"title": "三体", "bookId": "book-1"}},
                    ],
                }
            ]
        }
        with patch.object(self.api, "_request", return_value=response) as request:
            book_id = self.api.get_book_id_by_title(" 三体 ")

        self.assertEqual(book_id, "book-1")
        request.assert_called_once_with("/store/search", keyword="三体", scope=10)

    def test_get_book_id_by_title_returns_none_when_no_exact_match(self):
        response = {
            "results": [
                {"books": [{"bookInfo": {"title": "三体（全集）", "bookId": "book-1"}}]}
            ]
        }
        with patch.object(self.api, "_request", return_value=response):
            self.assertIsNone(self.api.get_book_id_by_title("三体"))

    def test_get_book_id_by_title_rejects_empty_title(self):
        with self.assertRaises(ValueError):
            self.api.get_book_id_by_title(" ")

    def test_missing_api_key_is_reported(self):
        with patch.dict("os.environ", {}, clear=True):
            api = WeReadAPI()
        with self.assertRaisesRegex(WeReadAPIError, "WEREAD_API_KEY"):
            api._request("/shelf/sync")

    def test_non_ascii_api_key_is_reported_without_sending_request(self):
        with patch.dict("os.environ", {"WEREAD_API_KEY": "wrk-中文"}):
            api = WeReadAPI()
        with patch("weread.weread.urllib.request.urlopen") as urlopen:
            with self.assertRaisesRegex(WeReadAPIError, "ASCII characters"):
                api._request("/shelf/sync")
        urlopen.assert_not_called()

    def test_json_round_trip_and_inclusive_date_filter(self):
        records = [
            {"timestamp": "2024-06-01 12:00:00", "content": "inside", "source": "other"},
            {"timestamp": "2024-06-02 00:00:00", "content": "end"},
            {"timestamp": "", "content": "no date"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "highlights.json"
            self.api.save_to_json(records, path)
            saved = json.loads(path.read_text(encoding="utf-8"))
            loaded = self.api.load_from_json(path)
            explicitly_loaded = self.api.load_from_json(
                path, version=self.api.JSON_VERSION
            )

        self.assertEqual(saved["version"], self.api.JSON_VERSION)
        self.assertEqual(saved["length"], len(records))
        self.assertEqual(
            saved["highlights"],
            [{**record, "source": "weread"} for record in records],
        )
        self.assertEqual(
            loaded,
            [{**record, "source": "weread"} for record in records],
        )
        self.assertEqual(explicitly_loaded, loaded)
        self.assertEqual(records[0]["source"], "other")
        filtered = self.api.filter_highlights_by_date(
            loaded, "2024-06-01", "2024-06-02"
        )
        self.assertEqual([item["content"] for item in filtered], ["inside", "end"])

    def test_get_all_highlights_follows_notebook_cursor(self):
        responses = [
            {"books": [{"bookId": "book-1", "sort": 10}], "hasMore": 1},
            {"books": [{"bookId": "book-2", "sort": 5}], "hasMore": 0},
        ]
        with patch.object(self.api, "_request", side_effect=responses) as request:
            with patch.object(
                self.api,
                "fetch_highlights",
                side_effect=lambda book_id: [{"book_id": book_id}],
            ):
                result = self.api.getAll_highlights()

        self.assertEqual(result, [{"book_id": "book-1"}, {"book_id": "book-2"}])
        self.assertEqual(request.call_args_list[0].kwargs, {"count": self.api.PAGE_SIZE})
        self.assertEqual(
            request.call_args_list[1].kwargs,
            {"count": self.api.PAGE_SIZE, "lastSort": 10},
        )

    def test_incremental_export_bootstraps_all_notebook_pages(self):
        first_book = {
            "bookId": "book-1",
            "sort": 20,
            "noteCount": 1,
            "reviewCount": 0,
            "bookmarkCount": 0,
        }
        second_book = {
            "bookId": "book-2",
            "sort": 10,
            "noteCount": 0,
            "reviewCount": 1,
            "bookmarkCount": 0,
        }
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "highlights.json"
            state_path = Path(directory) / "state.json"
            with (
                patch.object(
                    self.api,
                    "_request",
                    side_effect=[
                        {"books": [first_book], "hasMore": 1},
                        {"books": [second_book], "hasMore": 0},
                    ],
                ) as request,
                patch.object(
                    self.api,
                    "fetch_highlights_by_ids",
                    return_value=[
                        {"book_id": "book-1", "content": "划线"},
                        {"book_id": "book-2", "content": "评论"},
                    ],
                ) as fetch,
            ):
                count = self.api.export_incremental_highlights(
                    output_path, state_path
                )

            self.assertEqual(count, 2)
            self.assertEqual(
                [call.kwargs for call in request.call_args_list],
                [
                    {"count": self.api.PAGE_SIZE},
                    {"count": self.api.PAGE_SIZE, "lastSort": 20},
                ],
            )
            fetch.assert_called_once_with(["book-1", "book-2"])
            self.assertEqual(len(self.api.load_from_json(output_path)), 2)
            self.assertEqual(
                json.loads(state_path.read_text(encoding="utf-8")),
                {
                    "version": 1,
                    "books": {
                        "book-1": {
                            "sort": 20,
                            "noteCount": 1,
                            "reviewCount": 0,
                            "bookmarkCount": 0,
                        },
                        "book-2": {
                            "sort": 10,
                            "noteCount": 0,
                            "reviewCount": 1,
                            "bookmarkCount": 0,
                        },
                    },
                },
            )

    def test_incremental_export_refreshes_changed_books_and_keeps_old_books(self):
        unchanged_state = {
            "sort": 20,
            "noteCount": 1,
            "reviewCount": 0,
            "bookmarkCount": 0,
        }
        old_changed_state = {
            "sort": 10,
            "noteCount": 1,
            "reviewCount": 0,
            "bookmarkCount": 0,
        }
        new_changed_state = {
            "sort": 30,
            "noteCount": 2,
            "reviewCount": 0,
            "bookmarkCount": 0,
        }
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "highlights.json"
            state_path = Path(directory) / "state.json"
            self.api.save_to_json(
                [
                    {"book_id": "book-1", "content": "旧划线"},
                    {"book_id": "book-2", "content": "未变化"},
                    {"book_id": "book-removed", "content": "历史记录"},
                ],
                output_path,
            )
            state_path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "books": {
                            "book-1": old_changed_state,
                            "book-2": unchanged_state,
                        },
                    }
                ),
                encoding="utf-8",
            )
            with (
                patch.object(
                    self.api,
                    "_request",
                    return_value={
                        "books": [
                            {"bookId": "book-1", **new_changed_state},
                            {"bookId": "book-2", **unchanged_state},
                        ],
                        "hasMore": 0,
                    },
                ),
                patch.object(
                    self.api,
                    "fetch_highlights_by_ids",
                    return_value=[
                        {"book_id": "book-1", "content": "新划线一"},
                        {"book_id": "book-1", "content": "新划线二"},
                    ],
                ) as fetch,
            ):
                count = self.api.export_incremental_highlights(
                    output_path, state_path
                )

            fetch.assert_called_once_with(["book-1"])
            records = self.api.load_from_json(output_path)
            self.assertEqual(count, 4)
            self.assertEqual(
                {(record["book_id"], record["content"]) for record in records},
                {
                    ("book-1", "新划线一"),
                    ("book-1", "新划线二"),
                    ("book-2", "未变化"),
                    ("book-removed", "历史记录"),
                },
            )

    def test_incremental_export_skips_fetching_unchanged_books(self):
        book_state = {
            "sort": 20,
            "noteCount": 1,
            "reviewCount": 0,
            "bookmarkCount": 0,
        }
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "highlights.json"
            state_path = Path(directory) / "state.json"
            self.api.save_to_json(
                [{"book_id": "book-1", "content": "已有划线"}], output_path
            )
            state_path.write_text(
                json.dumps({"version": 1, "books": {"book-1": book_state}}),
                encoding="utf-8",
            )
            original_output = output_path.read_bytes()
            with (
                patch.object(
                    self.api,
                    "_request",
                    return_value={
                        "books": [{"bookId": "book-1", **book_state}],
                        "hasMore": 0,
                    },
                ),
                patch.object(
                    self.api, "fetch_highlights_by_ids"
                ) as fetch,
                patch.object(self.api, "save_to_json", wraps=self.api.save_to_json) as save,
            ):
                count = self.api.export_incremental_highlights(
                    output_path, state_path
                )

            self.assertEqual(count, 1)
            fetch.assert_not_called()
            save.assert_not_called()
            self.assertEqual(output_path.read_bytes(), original_output)

    def test_incremental_export_keeps_files_unchanged_if_fetch_fails(self):
        old_book_state = {
            "sort": 20,
            "noteCount": 1,
            "reviewCount": 0,
            "bookmarkCount": 0,
        }
        updated_book_state = {
            "sort": 30,
            "noteCount": 2,
            "reviewCount": 0,
            "bookmarkCount": 0,
        }
        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "highlights.json"
            state_path = Path(directory) / "state.json"
            self.api.save_to_json(
                [{"book_id": "book-1", "content": "原记录"}], output_path
            )
            state_path.write_text(
                json.dumps({"version": 1, "books": {"book-1": old_book_state}}),
                encoding="utf-8",
            )
            original_output = output_path.read_bytes()
            original_state = state_path.read_bytes()
            with (
                patch.object(
                    self.api,
                    "_request",
                    return_value={
                        "books": [{"bookId": "book-1", **updated_book_state}],
                        "hasMore": 0,
                    },
                ),
                patch.object(
                    self.api,
                    "fetch_highlights_by_ids",
                    side_effect=RuntimeError("请求失败"),
                ),
            ):
                with self.assertRaisesRegex(RuntimeError, "请求失败"):
                    self.api.export_incremental_highlights(
                        output_path, state_path
                    )

            self.assertEqual(output_path.read_bytes(), original_output)
            self.assertEqual(state_path.read_bytes(), original_state)

    def test_fetch_all_books_sorts_by_most_recent_reading_time(self):
        response = {
            "books": [
                {"bookId": "book-1", "title": "较早读的书", "readUpdateTime": 100},
                {"bookId": "book-2", "title": "最近读的书", "readUpdateTime": 300},
                {"bookId": "book-3", "title": "时间缺失的书"},
            ],
            "albums": [
                {
                    "albumInfo": {"albumId": "album-1", "name": "最近听的书"},
                    "albumInfoExtra": {"lectureReadUpdateTime": 200},
                }
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            filename = Path(directory) / "books.csv"
            with patch.object(self.api, "_request", return_value=response):
                result = self.api.fetch_all_books(filename)

            self.assertEqual(
                [item["book_id"] for item in result],
                ["book-2", "album-1", "book-1", "book-3"],
            )
            with filename.open(encoding="utf-8-sig", newline="") as csv_file:
                rows = list(csv.reader(csv_file))
            self.assertEqual(
                rows,
                [
                    ["最近读的书", "book-2", "1970-01-01 00:05:00"],
                    ["最近听的书", "album-1", "1970-01-01 00:03:20"],
                    ["较早读的书", "book-1", "1970-01-01 00:01:40"],
                    ["时间缺失的书", "book-3", ""],
                ],
            )

    def test_fetch_books_from_archive_returns_book_id_title_entries(self):
        shelf_response = {
            "books": [{"bookId": "book-1", "title": "书架中的书"}],
            "archive": [
                {"name": "待读书单", "bookIds": ["book-2", "book-1"]},
                {"name": "其他书单", "bookIds": []},
            ],
        }
        with patch.object(
            self.api,
            "_request",
            side_effect=[shelf_response, {"bookId": "book-2", "title": "书单里的书"}],
        ) as request:
            result = self.api.fetch_books_from_archive("待读书单")

        self.assertEqual(
            result,
            [
                {"book_id": "book-2", "title": "书单里的书"},
                {"book_id": "book-1", "title": "书架中的书"},
            ],
        )
        self.assertEqual(request.call_args_list[0].args, ("/shelf/sync",))
        self.assertEqual(
            request.call_args_list[1].args,
            ("/book/info",),
        )
        self.assertEqual(request.call_args_list[1].kwargs, {"bookId": "book-2"})

    def test_fetch_books_from_archive_returns_empty_for_unknown_name(self):
        with patch.object(
            self.api,
            "_request",
            return_value={"books": [], "archive": [{"name": "已存在", "bookIds": []}]},
        ):
            self.assertEqual(self.api.fetch_books_from_archive("不存在"), [])

    def test_fetch_all_archives_returns_archive_metadata(self):
        archives = [
            {"name": "待读书单", "bookIds": ["book-1", "book-2"]},
            {"name": "已读书单", "bookIds": ["book-3"], "custom": True},
        ]
        with patch.object(
            self.api, "_request", return_value={"archive": archives}
        ) as request:
            result = self.api.fetch_all_archives()

        self.assertEqual(result, archives)
        self.assertIsNot(result[0], archives[0])
        request.assert_called_once_with("/shelf/sync")

    def test_fetch_all_archives_rejects_invalid_archive_data(self):
        with patch.object(
            self.api, "_request", return_value={"archive": [{"name": "ok"}, None]}
        ):
            with self.assertRaises(WeReadAPIError):
                self.api.fetch_all_archives()

    def test_load_from_json_rejects_non_versioned_object(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "wrong.json"
            path.write_text(json.dumps({"not": "a list"}), encoding="utf-8")
            with self.assertRaises(ValueError):
                self.api.load_from_json(path)

    def test_migrate_legacy_json_writes_versioned_copy(self):
        records = [{"content": "摘录", "source": "other"}, {"content": "another"}]
        with tempfile.TemporaryDirectory() as directory:
            source_path = Path(directory) / "legacy.json"
            output_path = Path(directory) / "versioned.json"
            source_path.write_text(
                json.dumps(records, ensure_ascii=False), encoding="utf-8"
            )

            self.api.migrate_legacy_json(source_path, output_path)

            self.assertEqual(
                json.loads(source_path.read_text(encoding="utf-8")), records
            )
            migrated = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(
                migrated,
                {
                    "version": self.api.JSON_VERSION,
                    "length": len(records),
                    "highlights": records,
                },
            )
            self.assertEqual(self.api.load_from_json(output_path), records)

    def test_migrate_legacy_json_rejects_invalid_records(self):
        with tempfile.TemporaryDirectory() as directory:
            source_path = Path(directory) / "invalid.json"
            output_path = Path(directory) / "versioned.json"
            source_path.write_text(json.dumps([None]), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "list of highlight objects"):
                self.api.migrate_legacy_json(source_path, output_path)
            self.assertFalse(output_path.exists())

    def test_migrate_legacy_json_rejects_same_input_and_output(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.json"
            records = [{"content": "keep original"}]
            path.write_text(json.dumps(records), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "must be different"):
                self.api.migrate_legacy_json(path, path)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), records)

    def test_load_from_json_rejects_unsupported_versions(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "wrong-version.json"
            path.write_text(
                json.dumps({"version": "0.9", "highlights": []}), encoding="utf-8"
            )

            with self.assertRaisesRegex(ValueError, "Unsupported JSON version: 0.9"):
                self.api.load_from_json(path)
            with self.assertRaisesRegex(ValueError, "Unsupported JSON version: 0.9"):
                self.api.load_from_json(path, version="0.9")

    def test_load_from_json_rejects_invalid_highlights(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid-highlights.json"
            path.write_text(
                json.dumps({"version": self.api.JSON_VERSION, "highlights": [None]}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "list of highlight objects"):
                self.api.load_from_json(path)


if __name__ == "__main__":
    unittest.main()
