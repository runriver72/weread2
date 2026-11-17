"""关于 KOReader tools 的接口。
   python：3.12，需要安装：
       uv add opencv-python numpy Pillow
       uv add "rembg[cpu]"
"""


from pathlib import Path


class ToolsAPI:
    @staticmethod
    def remove_background_v3(filename: str) -> str:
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

        input_path = Path(filename)
        with Image.open(input_path) as image:
            result = remove(image.convert("RGBA"))

        output_path = input_path.with_name(
            "{}_rembg.png".format(input_path.stem)
        )
        result.convert("RGBA").save(output_path, "PNG")   # "LA" 可以试试是否为 灰度+透明 ？
        return str(output_path)
