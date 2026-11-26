"""关于 KOReader tools 的接口。
   python：3.12，需要安装：
       uv add opencv-python numpy Pillow
       uv add "rembg[cpu]"
"""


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
