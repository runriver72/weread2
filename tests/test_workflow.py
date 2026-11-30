import csv
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import call, patch

from workflow import (
    ACTIONS,
    INCREMENTAL_ALL_HIGHLIGHTS_JSON,
    INCREMENTAL_SYNC_STATE_JSON,
    _build_menu,
    convert_selected_json_to_md,
    export_all_highlights,
    export_archive_books,
    export_incremental_highlights,
    export_recent_highlights,
    export_selected_kindle_highlights,
    export_selected_lua_highlights,
    fetch_all_book_ids,
    get_book_id_by_title,
    main,
    remove_background_selected_jpg,
    resize_selected_image,
    print_unsynced_koreader_records,
    print_unsynced_records,
    _select_file,
    _select_files,
)


class WorkflowTests(unittest.TestCase):
    def test_print_unsynced_records_selects_sqlite_and_delegates(self):
        sqlite_file = Path("data") / "state.sqlite"
        counts = {"annotations": 1, "reviews": 0, "outbox": 1, "positions": 0}
        with (
            patch("workflow._select_file", return_value=sqlite_file) as select_file,
            patch("workflow.ToolsAPI.print_unsynced_records", return_value=counts) as print_records,
        ):
            result = print_unsynced_koreader_records()

        select_file.assert_called_once_with("sqlite")
        print_records.assert_called_once_with(sqlite_file)
        self.assertEqual(result, counts)

    def test_print_unsynced_records_does_nothing_without_selection(self):
        with (
            patch("workflow._select_file", return_value=None),
            patch("workflow.ToolsAPI.print_unsynced_records") as print_records,
            patch("builtins.print"),
        ):
            result = print_unsynced_records()

        print_records.assert_not_called()
        self.assertEqual(
            result,
            {"annotations": 0, "reviews": 0, "outbox": 0, "positions": 0},
        )

    def test_resize_selected_image_resizes_selected_files(self):
        image_files = [Path("data") / "cover.jpg", Path("data") / "photo.png"]
        output_files = [
            str(Path("data") / "cover_resized.jpg"),
            str(Path("data") / "photo_resized.png"),
        ]
        with (
            patch("workflow._select_files", return_value=image_files) as select_files,
            patch("builtins.input", return_value="800"),
            patch("workflow.ToolsAPI.resize_image", side_effect=output_files) as resize,
            patch("builtins.print"),
        ):
            resize_selected_image()

        select_files.assert_called_once_with("jpg,png")
        self.assertEqual(
            resize.call_args_list,
            [call(image_files[0], 800), call(image_files[1], 800)],
        )

    def test_resize_selected_image_does_nothing_without_selection(self):
        with (
            patch("workflow._select_files", return_value=[]),
            patch("builtins.input") as width_input,
            patch("workflow.ToolsAPI.resize_image") as resize,
            patch("builtins.print"),
        ):
            resize_selected_image()

        width_input.assert_not_called()
        resize.assert_not_called()

    def test_export_recent_highlights_filters_incremental_file_and_names_output(self):
        fixed_today = datetime(2026, 11, 3)
        highlights = [{"timestamp": "2026-11-02 12:00:00", "content": "划线"}]
        with tempfile.TemporaryDirectory() as directory:
            data_dir = Path(directory)
            with (
                patch("workflow.DATA_DIR", data_dir),
                patch("workflow.datetime") as datetime_class,
                patch("builtins.input", return_value="3"),
                patch("workflow.WeReadAPI") as api_class,
                patch("builtins.print"),
            ):
                datetime_class.now.return_value = fixed_today
                api = api_class.return_value
                api.load_from_json.return_value = highlights
                api.filter_highlights_by_date.return_value = highlights

                count = export_recent_highlights()

            output_file = data_dir / "filter_highlights(20261101-20261103).json"

        self.assertEqual(count, 1)
        api.load_from_json.assert_called_once_with(INCREMENTAL_ALL_HIGHLIGHTS_JSON)
        api.filter_highlights_by_date.assert_called_once_with(
            highlights, datetime(2026, 11, 1).date(), datetime(2026, 11, 3).date()
        )
        api.save_to_json.assert_called_once_with(highlights, output_file)

    def test_export_recent_highlights_rejects_non_positive_days(self):
        with (
            patch("builtins.input", return_value="0"),
            patch("workflow.WeReadAPI") as api_class,
            patch("builtins.print"),
        ):
            self.assertEqual(export_recent_highlights(), 0)

        api_class.assert_not_called()

    def test_select_file_returns_matching_file_by_number(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            (directory_path / "b.txt").touch()
            (directory_path / "a.txt").touch()
            (directory_path / "ignored.json").touch()

            with (
                patch("workflow.DATA_DIR", directory_path),
                patch("builtins.input", return_value="2"),
                patch("builtins.print"),
            ):
                selected = _select_file("txt")

        self.assertEqual(selected, directory_path / "b.txt")
        self.assertIsInstance(selected, Path)

    def test_select_file_supports_multiple_file_types(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            (directory_path / "cover.jpg").touch()
            (directory_path / "photo.png").touch()
            (directory_path / "ignored.txt").touch()

            with (
                patch("workflow.DATA_DIR", directory_path),
                patch("builtins.input", return_value="1"),
                patch("builtins.print"),
            ):
                selected = _select_file("jpg,png")

        self.assertEqual(selected, directory_path / "cover.jpg")
        self.assertIsInstance(selected, Path)

    def test_select_file_returns_none_for_invalid_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "a.txt").touch()
            with (
                patch("workflow.DATA_DIR", Path(directory)),
                patch("builtins.input", return_value="not a number"),
                patch("builtins.print"),
            ):
                self.assertIsNone(_select_file(".txt"))

    def test_select_file_returns_none_when_no_files_match(self):
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch("workflow.DATA_DIR", Path(directory)),
                patch("builtins.input") as input_prompt,
                patch("builtins.print"),
            ):
                self.assertIsNone(_select_file("json"))

        input_prompt.assert_not_called()

    def test_select_files_returns_matching_files_by_comma_separated_numbers(self):
        with tempfile.TemporaryDirectory() as directory:
            directory_path = Path(directory)
            (directory_path / "c.txt").touch()
            (directory_path / "a.txt").touch()
            (directory_path / "b.txt").touch()
            (directory_path / "ignored.json").touch()

            with (
                patch("workflow.DATA_DIR", directory_path),
                patch("builtins.input", return_value="3, 1"),
                patch("builtins.print"),
            ):
                selected = _select_files("txt")

        self.assertEqual(selected, [directory_path / "c.txt", directory_path / "a.txt"])
        self.assertTrue(all(isinstance(path, Path) for path in selected))

    def test_select_files_returns_empty_list_for_invalid_selection(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "a.txt").touch()
            with (
                patch("workflow.DATA_DIR", Path(directory)),
                patch("builtins.input", return_value="1, invalid"),
                patch("builtins.print"),
            ):
                self.assertEqual(_select_files("txt"), [])

    def test_select_files_returns_empty_list_when_no_files_match(self):
        with tempfile.TemporaryDirectory() as directory:
            with (
                patch("workflow.DATA_DIR", Path(directory)),
                patch("builtins.input") as input_prompt,
                patch("builtins.print"),
            ):
                self.assertEqual(_select_files("json"), [])

        input_prompt.assert_not_called()

    def test_convert_selected_json_to_md_uses_same_basename(self):
        json_file = Path("data") / "highlights.json"
        markdown_file = json_file.with_suffix(".md")
        highlights = [{"content": "划线"}]
        with (
            patch("workflow._select_file", return_value=json_file),
            patch("workflow.WeReadAPI") as api_class,
            patch("builtins.print"),
        ):
            api = api_class.return_value
            api.load_from_json.return_value = highlights

            convert_selected_json_to_md()

        api.load_from_json.assert_called_once_with(json_file)
        api.export_to_md.assert_called_once_with(highlights, markdown_file)

    def test_convert_selected_json_to_md_does_nothing_without_selection(self):
        with (
            patch("workflow._select_file", return_value=None),
            patch("workflow.WeReadAPI") as api_class,
            patch("builtins.print"),
        ):
            convert_selected_json_to_md()

        api_class.assert_not_called()

    def test_remove_background_selected_jpg_converts_selected_files(self):
        jpg_files = [Path("data") / "cover.jpg", Path("data") / "photo.png"]
        output_files = [
            str(Path("data") / "cover_rembg.png"),
            str(Path("data") / "photo_rembg.png"),
        ]
        with (
            patch("workflow._select_files", return_value=jpg_files) as select_files,
            patch(
                "workflow.ToolsAPI.remove_background_v3",
                side_effect=output_files,
            ) as remove_background,
            patch("builtins.print"),
        ):
            remove_background_selected_jpg()

        select_files.assert_called_once_with("jpg,png")
        self.assertEqual(
            remove_background.call_args_list,
            [call(jpg_files[0]), call(jpg_files[1])],
        )

    def test_remove_background_selected_jpg_does_nothing_without_selection(self):
        with (
            patch("workflow._select_files", return_value=[]),
            patch("workflow.ToolsAPI.remove_background_v3") as remove_background,
            patch("builtins.print"),
        ):
            remove_background_selected_jpg()

        remove_background.assert_not_called()

    def test_main_reprompts_for_invalid_choices_and_exits_on_zero(self):
        menu = _build_menu(ACTIONS)
        with (
            patch("builtins.input", side_effect=["abc", "9", "0"]),
            patch("builtins.print") as print_output,
        ):
            main()

        self.assertEqual(print_output.call_count, 6)
        self.assertEqual(print_output.call_args_list[0].args, (menu,))
        self.assertEqual(print_output.call_args_list[1].args, ("输入无效，请输入数字。",))
        self.assertEqual(print_output.call_args_list[2].args, (menu,))
        self.assertEqual(print_output.call_args_list[3].args, ("暂不支持选项 9，请重新选择。",))
        self.assertEqual(print_output.call_args_list[4].args, (menu,))
        self.assertEqual(print_output.call_args_list[5].args, ("已退出。",))

    def test_main_reprompts_after_action_error_and_success(self):
        menu = _build_menu(ACTIONS)
        with (
            patch("builtins.input", side_effect=["3", "3", "0"]),
            patch("workflow.fetch_all_book_ids", side_effect=[RuntimeError("请求失败"), ["book-1"]]),
            patch("builtins.print") as print_output,
        ):
            main()

        self.assertEqual(
            print_output.call_args_list[1].args,
            ("执行选项 3 时发生错误：请求失败",),
        )
        self.assertEqual(print_output.call_args_list[2].args, (menu,))
        self.assertEqual(print_output.call_args_list[4].args, (menu,))
        self.assertEqual(print_output.call_args_list[5].args, ("已退出。",))

    def test_fetch_all_book_ids_saves_books_and_reads_ids_from_file(self):
        with tempfile.TemporaryDirectory() as directory:
            filename = Path(directory) / "books.csv"

            def save_books(path):
                with Path(path).open("w", encoding="utf-8-sig", newline="") as output:
                    output.write("示例书,book-1,2026-10-21 12:00:00\n")
                    output.write("另一本文,book-2,\n")

            with patch("workflow.WeReadAPI") as api_class:
                api = api_class.return_value
                api.fetch_all_books.side_effect = save_books

                book_ids = fetch_all_book_ids(filename)

        self.assertEqual(book_ids, ["book-1", "book-2"])
        api.fetch_all_books.assert_called_once_with(filename)

    def test_export_all_highlights_fetches_and_saves_to_requested_file(self):
        highlights = [{"book_title": "示例书", "content": "划线内容"}]
        with patch("workflow.WeReadAPI") as api_class:
            api = api_class.return_value
            api.getAll_highlights.return_value = highlights

            count = export_all_highlights(Path("output.json"))

        self.assertEqual(count, 1)
        api.getAll_highlights.assert_called_once_with()
        api.save_to_json.assert_called_once_with(highlights, Path("output.json"))

    def test_export_selected_lua_highlights_parses_and_saves_selected_files(self):
        lua_files = [Path("first.lua"), Path("second.lua")]
        highlights = [{"book_title": "示例书", "content": "划线内容"}]
        with tempfile.TemporaryDirectory() as directory:
            data_dir = Path(directory) / "data"
            with (
                patch("workflow.DATA_DIR", data_dir),
                patch("workflow._select_files", return_value=lua_files) as select_files,
                patch("workflow.LuaAPI") as api_class,
                patch("workflow.CURRENT_DATE", "20261105"),
                patch("builtins.print"),
            ):
                api = api_class.return_value
                api.parse_lua_files.return_value = highlights

                count = export_selected_lua_highlights()

        self.assertEqual(count, 1)
        select_files.assert_called_once_with("lua")
        api.parse_lua_files.assert_called_once_with(lua_files)
        api.save_to_json.assert_called_once_with(
            highlights, data_dir / "select_lua_20261105.json"
        )

    def test_export_selected_lua_highlights_does_nothing_without_selection(self):
        with (
            patch("workflow._select_files", return_value=[]),
            patch("workflow.LuaAPI") as api_class,
            patch("builtins.print"),
        ):
            self.assertEqual(export_selected_lua_highlights(), 0)

        api_class.assert_not_called()

    def test_export_selected_kindle_highlights_parses_and_saves_selected_files(self):
        kindle_files = [Path("first.md"), Path("second.md")]
        highlights = [{"book_title": "示例书", "content": "划线内容"}]
        with tempfile.TemporaryDirectory() as directory:
            data_dir = Path(directory) / "data"
            with (
                patch("workflow.DATA_DIR", data_dir),
                patch("workflow._select_files", return_value=kindle_files) as select_files,
                patch("workflow.KindleAPI") as api_class,
                patch("workflow.CURRENT_DATE", "20261105"),
                patch("builtins.print"),
            ):
                api = api_class.return_value
                api.parse_kindle_mds.return_value = highlights

                count = export_selected_kindle_highlights()

        self.assertEqual(count, 1)
        select_files.assert_called_once_with("md")
        api.parse_kindle_mds.assert_called_once_with(kindle_files)
        api.save_to_json.assert_called_once_with(
            highlights, data_dir / "select_kindle_20261105.json"
        )

    def test_export_selected_kindle_highlights_does_nothing_without_selection(self):
        with (
            patch("workflow._select_files", return_value=[]),
            patch("workflow.KindleAPI") as api_class,
            patch("builtins.print"),
        ):
            self.assertEqual(export_selected_kindle_highlights(), 0)

        api_class.assert_not_called()

    def test_selected_kindle_export_is_available_from_menu(self):
        kindle_action = next(action for action in ACTIONS if action.key == "11")
        self.assertIs(kindle_action.handler, export_selected_kindle_highlights)

    def test_selected_lua_export_is_available_from_menu(self):
        lua_action = next(action for action in ACTIONS if action.key == "10")
        self.assertIs(lua_action.handler, export_selected_lua_highlights)

    def test_remove_background_is_available_from_menu(self):
        action = next(action for action in ACTIONS if action.key == "12")
        self.assertIs(action.handler, remove_background_selected_jpg)

    def test_resize_image_is_available_from_menu(self):
        action = next(action for action in ACTIONS if action.key == "13")
        self.assertIs(action.handler, resize_selected_image)

    def test_incremental_export_is_available_from_menu(self):
        incremental_action = next(action for action in ACTIONS if action.key == "8")
        with patch("workflow.WeReadAPI") as api_class:
            incremental_action.handler()

        api_class.return_value.export_incremental_highlights.assert_called_once_with(
            INCREMENTAL_ALL_HIGHLIGHTS_JSON, INCREMENTAL_SYNC_STATE_JSON
        )

    def test_export_archive_books_saves_books_to_group_named_txt_file(self):
        books = [
            {"title": "示例书", "book_id": "book-1"},
            {"title": "另一本文", "book_id": "book-2"},
        ]
        with tempfile.TemporaryDirectory() as directory:
            data_dir = Path(directory) / "data"
            with (
                patch("workflow.DATA_DIR", data_dir),
                patch("builtins.input", return_value="  我的书单  "),
                patch("workflow.WeReadAPI") as api_class,
                patch("builtins.print"),
            ):
                api_class.return_value.fetch_books_from_archive.return_value = books

                count = export_archive_books()

            output_file = data_dir / "我的书单.txt"
            with output_file.open("r", encoding="utf-8-sig", newline="") as source:
                rows = list(csv.reader(source))

        self.assertEqual(count, 2)
        self.assertEqual(rows, [["示例书", "book-1"], ["另一本文", "book-2"]])
        api_class.return_value.fetch_books_from_archive.assert_called_once_with("我的书单")

    def test_export_archive_books_rejects_invalid_filename(self):
        with (
            patch("builtins.input", return_value="../书单"),
            patch("workflow.WeReadAPI") as api_class,
        ):
            with self.assertRaises(ValueError):
                export_archive_books()

        api_class.return_value.fetch_books_from_archive.assert_not_called()

    def test_export_archive_books_skips_empty_name(self):
        with (
            patch("builtins.input", return_value="  "),
            patch("workflow.WeReadAPI") as api_class,
            patch("builtins.print"),
        ):
            self.assertEqual(export_archive_books(), 0)

        api_class.assert_not_called()

    def test_get_book_id_by_title_prompts_and_prints_id(self):
        with (
            patch("builtins.input", return_value=" 三体 "),
            patch("workflow.WeReadAPI") as api_class,
            patch("builtins.print") as print_output,
        ):
            api_class.return_value.get_book_id_by_title.return_value = "book-1"

            get_book_id_by_title()

        api_class.return_value.get_book_id_by_title.assert_called_once_with("三体")
        print_output.assert_called_once_with("book-1")

    def test_get_book_id_by_title_reports_when_not_found(self):
        with (
            patch("builtins.input", return_value="三体"),
            patch("workflow.WeReadAPI") as api_class,
            patch("builtins.print") as print_output,
        ):
            api_class.return_value.get_book_id_by_title.return_value = None

            get_book_id_by_title()

        print_output.assert_called_once_with("未找到书籍：三体")


if __name__ == "__main__":
    unittest.main()
