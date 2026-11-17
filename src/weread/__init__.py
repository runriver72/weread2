from weread.kindle import KindleAPI
from weread.lua import LuaAPI
from weread.weread import WeReadAPI, WeReadAPIError

def main() -> None:
    print("weread2，一个用于导出微信读书划线和评论的工具。")


__all__ = ["KindleAPI", "LuaAPI", "WeReadAPI", "WeReadAPIError", "main"]
