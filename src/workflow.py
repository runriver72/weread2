"""Workflow for exporting all personal WeRead highlights and comments."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Optional, Sequence, Union

from koreader import ToolsAPI
from weread import KindleAPI, LuaAPI, WeReadAPI


DATA_DIR = Path(".\\data")

CURRENT_DATE = datetime.now().strftime("%Y%m%d")
# 导出所有划线和评论的 JSON 文件路径
ALL_HIGHLIGHTS_JSON = DATA_DIR / f"all_highlights_{CURRENT_DATE}.json"
# 增量导出数据与同步状态
INCREMENTAL_ALL_HIGHLIGHTS_JSON = DATA_DIR / "all_highlights_incremental.json"
INCREMENTAL_SYNC_STATE_JSON = DATA_DIR / "all_highlights_incremental_state.json"
# 导出所有读过的书籍目录列表的 TXT 文件路径
ALL_BOOKS = DATA_DIR / f"all_books_{CURRENT_DATE}.txt"
# 导出给定书籍目录列表中书籍的划线和评论的 JSON 文件路径
SELECTED_HIGHLIGHTS_JSON = DATA_DIR / f"selected_books_{CURRENT_DATE}.json"
# 导出给定kindle高亮文件的json文件路径
KINDLE_HIGHLIGHTS_JSON = DATA_DIR / f"kindle_highlights_{CURRENT_DATE}.json"



def _read_book_ids(filename: Union[str, Path]) -> list[str]:
    """Read book IDs from a CSV/TXT export file created by WeReadAPI."""
    file_path = Path(filename)
    with file_path.open("r", encoding="utf-8-sig", newline="") as input_file:
        return [
            row[1]
            for row in csv.reader(input_file)
            if len(row) > 1 and row[1]
        ]


def _normalize_extensions(file_type: str) -> list[str]:
    """将文件类型字符串规范化为扩展名列表，支持单个或多个类型。"""
    extensions = {
        part.strip().lstrip(".").lower()
        for part in file_type.split(",")
        if part.strip()
    }
    return sorted(extension for extension in extensions if extension)


def _select_file(file_type: str) -> Optional[Path]:
    """显示DATA_DIR目录中的匹配文件并返回选中的文件路径。支持例如 jpg 或 jpg,png。"""
    extensions = _normalize_extensions(file_type)
    if not extensions or not DATA_DIR.is_dir():
        return None

    files = sorted(
        (
            path
            for path in DATA_DIR.iterdir()
            if path.is_file() and path.suffix.lower().lstrip(".") in extensions
        ),
        key=lambda path: path.name.lower(),
    )
    if not files:
        print(f"目录 {DATA_DIR} 中没有 {', '.join(extensions)} 类型的文件。")
        return None

    print("请选择文件：")
    for index, path in enumerate(files, start=1):
        print(f"{index}. {path.name}")

    choice = input("请输入文件前面的数字：").strip()
    if not choice.isdecimal():
        return None

    selected_index = int(choice) - 1
    if not 0 <= selected_index < len(files):
        return None
    return files[selected_index]


def _select_files(file_type: str) -> list[Path]:
    """显示DATA_DIR目录中的匹配文件并返回选中的路径列表。支持例如 jpg 或 jpg,png。"""
    extensions = _normalize_extensions(file_type)
    if not extensions or not DATA_DIR.is_dir():
        return []

    files = sorted(
        (
            path
            for path in DATA_DIR.iterdir()
            if path.is_file() and path.suffix.lower().lstrip(".") in extensions
        ),
        key=lambda path: path.name.lower(),
    )
    if not files:
        
        print(f"目录 {DATA_DIR} 中没有 {', '.join(extensions)} 类型的文件。")
        return []

    print("请选择文件：")
    for index, path in enumerate(files, start=1):
        print(f"{index}. {path.name}")

    choices = input("请输入文件前面的数字（多个文件用逗号分隔）：").strip().split(",")
    if any(not choice.strip().isdecimal() for choice in choices):
        print("输入无效，请输入数字。")
        return []

    selected_indices = [int(choice.strip()) - 1 for choice in choices]
    if any(not 0 <= index < len(files) for index in selected_indices):
        print("选择的文件索引有超出范围的情况。")
        return []
    return [files[index] for index in selected_indices]


def export_all_highlights(filename: Union[str, Path]) -> int:
    """Fetch all highlights and comments, save them as JSON, and return the count."""
    api = WeReadAPI()
    highlights = api.getAll_highlights()
    api.save_to_json(highlights, filename)
    return len(highlights)


def export_incremental_highlights(
    filename: Union[str, Path] = INCREMENTAL_ALL_HIGHLIGHTS_JSON,
    state_filename: Union[str, Path] = INCREMENTAL_SYNC_STATE_JSON,
) -> int:
    """Delegate incremental export to the WeRead API client."""
    return WeReadAPI().export_incremental_highlights(filename, state_filename)


def export_recent_highlights() -> int:
    """Export records from the incremental JSON file within the requested recent days."""
    days_input = input("请输入最近天数 N（包含今天）：").strip()
    if not days_input.isdecimal() or int(days_input) < 1:
        print("天数必须是大于 0 的整数。")
        return 0

    days = int(days_input)
    end_date = datetime.now().date()
    start_date = end_date - timedelta(days=days - 1)
    api = WeReadAPI()
    highlights = api.load_from_json(INCREMENTAL_ALL_HIGHLIGHTS_JSON)
    filtered_highlights = api.filter_highlights_by_date(
        highlights, start_date, end_date
    )
    output_file = DATA_DIR / (
        f"filter_highlights({start_date:%Y%m%d}-{end_date:%Y%m%d}).json"
    )
    api.save_to_json(filtered_highlights, output_file)
    print(
        f"已保存最近 {days} 天的 {len(filtered_highlights)} 条划线和评论到 "
        f"{output_file}"
    )
    return len(filtered_highlights)


def convert_selected_json_to_md() -> None:
    """Convert a user-selected JSON file in the data directory to Markdown."""
    json_file = _select_file("json")
    if json_file is None:
        print("未选择 JSON 文件。")
        return

    markdown_file = json_file.with_suffix(".md")
    api = WeReadAPI()
    highlights = api.load_from_json(json_file)
    api.export_to_md(highlights, markdown_file)
    print(f"已保存 Markdown 文件到 {markdown_file}")


def merge_json_markdown() -> None:
    """Merge multiple JSON files into a single Markdown file."""
    json_files = _select_files("json")
    if not json_files:
        print("未选择 JSON 文件。")
        return

    print(f"开始合并 {len(json_files)} 个 JSON 文件为 Markdown 文件...")
    output_file = Path(DATA_DIR / f"merged_highlights_{CURRENT_DATE}.md")
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    ## Write metadata header to the Markdown file
    property_str = f"""---
"created": "{datetime.now().strftime("%Y-%m-%d")}"
"version": "0.2.0"
"数据来源":
"""
    for json_path in json_files:
        property_str += f"    - {str(json_path)}\n"
    property_str += "---\n"
    with output_file.open("w", encoding="utf-8") as output:
        output.write(property_str)

    ## Load highlights from all selected JSON files and merge them
    merged_highlights = []
    api = WeReadAPI()
    for json_file in json_files:
        highlights = api.load_from_json(json_file)
        merged_highlights.extend(highlights)
        print(f"...已加载 {len(highlights)} 条记录从 {json_file}")

    api.export_to_md(merged_highlights, output_file)
    print(f"已合并并输出到 Markdown 文件 {output_file}")


def fetch_all_book_ids(filename: Union[str, Path]) -> list[str]:
    """Fetch all shelf books and return their IDs from the export file."""
    api = WeReadAPI()
    api.fetch_all_books(filename)
    return _read_book_ids(filename)


def export_all_books() -> int:
    """Export all shelf books and audiobooks to the current books file."""
    book_ids = fetch_all_book_ids(ALL_BOOKS)
    print(f"已保存 {len(book_ids)} 本书籍到 {ALL_BOOKS}")
    return len(book_ids)


def export_archive_books() -> int:
    """Export books from a prompted shelf archive to a matching TXT file."""
    archive_name = input("请输入书架分组名称：").strip()
    if not archive_name:
        print("书架分组名称不能为空。")
        return 0

    reserved_names = {
        "CON", "PRN", "AUX", "NUL",
        *(f"COM{index}" for index in range(1, 10)),
        *(f"LPT{index}" for index in range(1, 10)),
    }
    if (
        any(character in '<>:"/\\|?*' for character in archive_name)
        or archive_name.endswith((" ", "."))
        or archive_name.split(".", maxsplit=1)[0].upper() in reserved_names
    ):
        raise ValueError(f"书架分组名称不能用作文件名：{archive_name}")

    books = WeReadAPI().fetch_books_from_archive(archive_name)
    output_file = DATA_DIR / f"{archive_name}_{CURRENT_DATE}.txt"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with output_file.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.writer(output)
        writer.writerows((book["title"], book["book_id"]) for book in books)
    print(f"已保存 {len(books)} 本书籍到 {output_file}")
    return len(books)


def export_selected_book_highlights() -> None:
    """Export highlights and comments for books listed in a selected TXT file."""
    books_file = _select_file("txt")
    if books_file is None:
        print("未选择书籍目录文件。")
        return

    book_ids = _read_book_ids(books_file)
    api = WeReadAPI()
    highlights = api.fetch_highlights_by_ids(book_ids)
    api.save_to_json(highlights, SELECTED_HIGHLIGHTS_JSON)
    print(
        f"已保存 {len(book_ids)} 本书籍中的 {len(highlights)} 条划线和评论到 "
        f"{SELECTED_HIGHLIGHTS_JSON}"
    )


def export_selected_lua_highlights() -> int:
    """Parse selected Lua annotation files and save their highlights as JSON."""
    lua_files = _select_files("lua")
    if not lua_files:
        print("未选择 Lua 文件。")
        return 0

    print(f"开始分析 {len(lua_files)} 个 Lua 文件...")
    api = LuaAPI()
    highlights = api.parse_lua_files(lua_files)
    output_file = DATA_DIR / f"select_lua_{CURRENT_DATE}.json"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    api.save_to_json(highlights, output_file)
    print(f"已保存 {len(highlights)} 条划线和评论到 {output_file}")
    return len(highlights)


def export_selected_kindle_highlights() -> int:
    """Parse selected Kindle Markdown files and save their highlights as JSON."""
    kindle_files = _select_files("md")
    if not kindle_files:
        print("未选择 Kindle 文件。")
        return 0

    print(f"开始分析 {len(kindle_files)} 个 Kindle 文件...")
    api = KindleAPI()
    highlights = api.parse_kindle_mds(kindle_files)
    output_file = DATA_DIR / f"select_kindle_{CURRENT_DATE}.json"
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    api.save_to_json(highlights, output_file)
    print(f"已保存 {len(highlights)} 条划线和评论到 {output_file}")
    return len(highlights)


def get_book_id_by_title() -> None:
    """Prompt for a book title and print its WeRead book ID."""
    title = input("请输入书籍名称：").strip()
    api = WeReadAPI()
    book_id = api.get_book_id_by_title(title)
    if book_id is None:
        print(f"未找到书籍：{title}")
        return
    print(book_id)


def remove_background_selected_jpg() -> None:
    """Remove the background from selected JPG|PNG files."""
    jpg_files = _select_files("jpg,png")
    if not jpg_files:
        print("未选择 JPG 或 PNG 文件。")
        return

    for jpg_file in jpg_files:
        output_file = ToolsAPI.remove_background_v3(jpg_file)
        print(f"已保存背景透明 PNG 到 {output_file}")


def resize_selected_image() -> None:
    """选择多个图片文件并按指定宽度等比例缩放。"""
    image_files = _select_files("jpg,png")
    if not image_files:
        print("未选择 JPG 或 PNG 图片文件。")
        return

    width_input = input("请输入图片宽度（像素）：").strip()
    if not width_input.isdecimal() or int(width_input) <= 0:
        print("图片宽度必须是大于 0 的整数。")
        return

    width = int(width_input)
    for image_file in image_files:
        output_file = ToolsAPI.resize_image(image_file, width)
        print(f"已保存缩放后的图片到 {output_file}")


def print_unsynced_koreader_records() -> dict[str, int]:
    """选择 SQLite 数据库并打印其中未同步的 KOReader 记录。"""
    sqlite_file = _select_file("sqlite")
    if sqlite_file is None:
        print("未选择 SQLite 数据库文件。")
        return {"annotations": 0, "reviews": 0, "outbox": 0, "positions": 0}
    return ToolsAPI.print_unsynced_records(sqlite_file)



@dataclass(frozen=True)
class Action:
    """Menu item paired with the function it triggers."""
    key: str
    label: str
    handler: Optional[Callable[[], object]] = None


def _build_actions() -> list[Action]:
    """Assemble menu actions with label-to-handler mapping."""
    return [
        Action("1", "全量导出所有划线和评论到 JSON 文件(耗时)",
            lambda: print(
                f"已保存 {export_all_highlights(ALL_HIGHLIGHTS_JSON)} 条划线和评论到 {ALL_HIGHLIGHTS_JSON}"
            ),
        ),
        Action("2", f"增量导出/更新所有划线和评论到{INCREMENTAL_ALL_HIGHLIGHTS_JSON}",
                    lambda: export_incremental_highlights(),
                ),
        Action("3", "从增量库中导出最近N天的划线和评论到 JSON 文件", export_recent_highlights),
        Action("4", "生成[书籍目录]列表(书架内给定分组)", export_archive_books),
        Action("5", "导出[书籍目录]中书籍的划线和评论", export_selected_book_highlights),
        Action("8", "选择多个 Lua 文件并提取划线和评论到 JSON 文件", export_selected_lua_highlights),
        Action("9", "选择多个 Kindle 文件提取划线和评论到 JSON 文件", export_selected_kindle_highlights),
        Action("6", "查询书籍ID", get_book_id_by_title),
        Action("7", "导出书架中的书籍名称/ID保存到文件中", export_all_books),
        Action("10", "转换一个JSON文件为Markdown文件", convert_selected_json_to_md),
        Action("11", "合并多个JSON文件为Markdown文件", merge_json_markdown),
        Action("12", "选择一个图片文件并去除背景保存为PNG", remove_background_selected_jpg),
        Action("13", "调整图片尺寸", resize_selected_image),
        Action("14", "查看 KOReader SQLite 数据库中的未同步记录", print_unsynced_koreader_records),
        Action("0", "退出"),
    ]

def _build_menu(actions: Sequence[Action]) -> str:
    """Render the menu text from action definitions."""
    lines = [f"{action.key}. {action.label}" for action in actions]
    lines.append("请选择操作（输入数字）：")
    return "\n".join(lines)

ACTIONS = _build_actions()

def main() -> None:
    actions_by_key = {action.key: action for action in ACTIONS}
    menu_text = _build_menu(ACTIONS)

    while True:
        print("\n" + "=" * 40)
        print(menu_text, end="")
        choice = input().strip()
        if not choice.isdecimal():
            print("输入无效，请输入数字。")
            continue

        if choice == "0":
            print("已退出。")
            return

        action = actions_by_key.get(choice)
        if action is None or action.handler is None:
            print(f"暂不支持选项 {choice}，请重新选择。")
            continue

        try:
            action.handler()
        except Exception as exc:
            print(f"执行选项 {choice} 时发生错误：{exc}")

        input("按回车键继续...")


if __name__ == "__main__":
    main()
