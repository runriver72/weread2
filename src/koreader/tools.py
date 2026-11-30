"""关于 KOReader tools 的接口。
   python：3.12，需要安装：
       uv add opencv-python numpy Pillow
       uv add "rembg[cpu]"
"""


import json
import sqlite3
from pathlib import Path


class ToolsAPI:
    @staticmethod
    def resize_image(filename: Path, width: int) -> str:
        """按指定宽度等比例缩放图片，并保存为单独的结果文件。"""
        if not isinstance(filename, Path):
            raise TypeError("filename 必须是 pathlib.Path")
        if not isinstance(width, int) or isinstance(width, bool) or width <= 0:
            raise ValueError("width 必须是大于 0 的整数")

        from PIL import Image

        output_path = filename.with_name(
            "{}_resized{}".format(filename.stem, filename.suffix)
        )
        with Image.open(filename) as image:
            original_width, original_height = image.size
            if original_width <= 0:
                raise ValueError("图片宽度必须大于 0")

            height = round(original_height * width / original_width)
            height = max(1, height)
            resized = image.resize(
                (width, height),
                resample=Image.Resampling.LANCZOS,
            )
            resized.save(output_path)

        return str(output_path)

    @staticmethod
    def remove_color_background(filename: Path, r: int, g: int, b: int) -> str:
        """将图片中指定的 RGB 颜色设为透明，并保存为透明 PNG。"""
        if not isinstance(filename, Path):
            raise TypeError("filename 必须是 pathlib.Path")
        for value, name in ((r, "r"), (g, "g"), (b, "b")):
            if not isinstance(value, int) or isinstance(value, bool):
                raise TypeError("{} 必须是 0 到 255 的整数".format(name))
            if not 0 <= value <= 255:
                raise ValueError("{} 必须是 0 到 255 的整数".format(name))

        import numpy as np
        from PIL import Image

        output_path = filename.with_name(
            "{}_transparent.png".format(filename.stem)
        )
        with Image.open(filename) as image:
            pixels = np.array(image.convert("RGBA"))
            matching_pixels = np.all(pixels[:, :, :3] == (r, g, b), axis=2)
            pixels[matching_pixels, 3] = 0
            Image.fromarray(pixels).save(output_path, "PNG")

        return str(output_path)

    @staticmethod
    def remove_background_v3(filename: Path) -> str:
        """使用本地预训练模型去除背景，并保存为透明 PNG。"""
        from PIL import Image

        try:
            from rembg import remove
        except ModuleNotFoundError as exc:
            if exc.name != "rembg":
                raise
            raise ImportError(
                '此方法需要 rembg，请运行 `uv add "rembg[cpu]"` 安装。'
            ) from exc

        if not isinstance(filename, Path):
            raise TypeError("filename 必须是 pathlib.Path")

        input_path = filename
        with Image.open(input_path) as image:
            result = remove(image.convert("RGBA"))

        output_path = input_path.with_name(
            "{}_rembg.png".format(input_path.stem)
        )
        result.convert("RGBA").save(output_path, "PNG")   # "LA" 可以试试是否为 灰度+透明 ？
        return str(output_path)

    @staticmethod
    def print_unsynced_records(filename: Path) -> dict[str, int]:
        """Print unsynchronized KOReader records from a SQLite database."""
        if not isinstance(filename, Path):
            raise TypeError("filename 必须是 pathlib.Path")
        if not filename.is_file():
            raise FileNotFoundError("SQLite 数据库文件不存在：{}".format(filename))

        counts = {
            "annotations": 0,
            "reviews": 0,
            "outbox": 0,
            "positions": 0,
        }

        connection = sqlite3.connect(filename)
        try:
            cursor = connection.cursor()

            try:
                cursor.execute(
                    "SELECT BOOK_ID, DATA FROM annotations "
                    "WHERE REMOTE_ID IS NULL AND DELETED = 0"
                )
                annotation_rows = cursor.fetchall()
            except sqlite3.OperationalError:
                annotation_rows = []
            if annotation_rows:
                print("\n\n发现annotations表中未同步的划线和评论记录：")
                for book_id, data in annotation_rows:
                    print("BOOK_ID: {}".format(book_id))
                    print("DATA: {}".format(data))
                    print("----------------")
                counts["annotations"] = len(annotation_rows)

            try:
                cursor.execute(
                    "SELECT BOOK_ID, DATA FROM reviews "
                    "WHERE REMOTE_ID IS NULL AND DELETED = 0"
                )
                review_rows = cursor.fetchall()
            except sqlite3.OperationalError:
                review_rows = []
            if review_rows:
                print("\n\n发现reviews表中未同步的划线和评论记录：")
                for book_id, data in review_rows:
                    print("BOOK_ID: {}".format(book_id))
                    print("DATA: {}".format(data))
                    print("----------------")
                counts["reviews"] = len(review_rows)

            try:
                cursor.execute(
                    "SELECT DATA FROM outbox "
                    "WHERE STATE IS NULL OR STATE != 'confirmed'"
                )
                outbox_rows = cursor.fetchall()
            except sqlite3.OperationalError:
                outbox_rows = []
            if outbox_rows:
                print("\n\n发现outbox表中未同步的划线和评论记录：")
                for (data,) in outbox_rows:
                    print("DATA: {}".format(data))
                    print("----------------")
                counts["outbox"] = len(outbox_rows)

            try:
                cursor.execute("SELECT BOOK_ID, SLOT, DATA FROM positions")
                position_rows = cursor.fetchall()
            except sqlite3.OperationalError:
                position_rows = []
            local_positions = []
            for book_id, slot, data in position_rows:
                parsed_data = data
                if isinstance(data, bytes):
                    try:
                        parsed_data = data.decode("utf-8")
                    except UnicodeDecodeError:
                        continue
                if isinstance(parsed_data, str):
                    try:
                        parsed_data = json.loads(parsed_data)
                    except (json.JSONDecodeError, TypeError):
                        continue
                if (
                    isinstance(parsed_data, dict)
                    and parsed_data.get("mapping") == "local-only"
                ):
                    local_positions.append((book_id, slot, data))

            if local_positions:
                print("\n\n发现positions表中未同步的划线和评论记录：")
                for book_id, slot, data in local_positions:
                    print("BOOK_ID: {}".format(book_id))
                    print("SLOT: {}".format(slot))
                    print("DATA: {}".format(data))
                    print("----------------")
                counts["positions"] = len(local_positions)
        finally:
            connection.close()

        return counts