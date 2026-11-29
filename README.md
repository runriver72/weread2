# 微信读书个人划线导出

`WeReadAPI` 使用 Agent API Gateway 获取当前 API Key 对应用户的个人划线和想法/点评。
需要先设置 `WEREAD_API_KEY`（`wrk-...` 格式）；密钥仅从环境变量读取。

```python
from weread import WeReadAPI

api = WeReadAPI()
book_id = api.get_book_id_by_title("书名")
highlights = api.fetch_highlights("书籍ID")
books = api.fetch_books_from_archive("书单名称")
archives = api.fetch_all_archives()
api.save_to_json(highlights, "highlights.json")
api.export_incremental_highlights(
    "data/all_highlights_incremental.json",
    "data/all_highlights_incremental_state.json",
)
api.export_to_md(highlights, "highlights.md")
```

`get_book_id_by_title` 根据精确书名搜索电子书，找到时返回书籍 ID，未找到时返回 `None`。
`fetch_books_from_archive` 根据书架中的书单名称返回书籍数组，元素格式为
`{"book_id": "书籍ID", "title": "书名"}`，与 `fetch_all_books` 一致；书单不存在时返回空数组。
`fetch_all_archives` 返回所有书单的接口信息数组，每项包含书单名称 `name` 和书籍 ID 数组 `bookIds`。

运行交互式工作流时，可以选择“导出书架分组内书籍列表”，输入分组名称后，
书籍列表会保存到 `data/<分组名称>.txt`，每行包含书名和书籍 ID。

`WeReadAPI.export_incremental_highlights(filename, state_filename)` 是增量导出的公开接口。
交互菜单选项 8 通过该接口增量导出所有划线和评论。首次运行保存到
`data/all_highlights_incremental.json`；之后只重新获取笔记状态有变化的书籍，
并更新该文件。书籍概览状态保存在 `data/all_highlights_incremental_state.json`，
请保留这两个文件以继续增量同步。书籍不再出现在笔记本列表时，其已有记录会保留。

交互菜单选项 9 可从 `data/all_highlights_incremental.json` 筛选最近 N 天的划线和评论
并保存为 `data/filter_highlights(起始日期-结束日期).json`。N 为正整数，按日历日计算且包含今天。

交互菜单选项 11 可选择多个 Kindle Markdown 文件并分析划线和笔记，结果保存到
`data/select_kindle_YYYYMMDD.json`；每条记录会标记来源为 `kindle`。

`fetch_highlights` 返回的记录包含 `book_title`、`chapter_title`、`content`、
`timestamp`（UTC 时间，格式为 `YYYY-MM-DD HH:MM:SS`）、`note`（点评文本列表）
和 `record_type`。可以可靠匹配到划线的点评会合并到其 `note`；未能确定对应划线的
点评会作为独立记录保留。记录按章节顺序及章节内的位置范围排序；没有具体位置的章节点评
排在该章末尾，没有章节位置的整本书点评排在全书内容之后。书架导出包含电子书和有声书专辑；
微信读书的划线接口仅适用于电子书。`getAll_highlights()` 获取有笔记的书籍，按接口游标分页。
`save_to_json` 输出包含 `version`、`length` 和 `highlights` 字段的 JSON 对象，
其中 `length` 是记录总数，版本号由 `WeReadAPI.JSON_VERSION` 指定；
`load_from_json` 会校验文件版本后返回划线记录列表。