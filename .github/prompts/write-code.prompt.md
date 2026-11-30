---
name: write-code
description: "在当前项目中实现代码需求，并运行针对性验证。"
agent: agent
---

请根据当前对话中的需求，在这个项目中实现代码修改。

1. 先阅读相关实现、相邻测试和项目配置，遵循现有结构与风格。
2. 明确要改变的行为，优先做范围最小的修改，不改无关内容。
3. 修改后运行最相关的测试、检查或构建命令；如果无法运行，说明原因。
4. 最后简要说明改动内容、验证结果和仍需注意的问题。

## 创建weread.py文件

本部分将主要实现一个名为 `weread.py` 的 Python 文件，该文件将包含与“微信读书”相关的API功能。以下是具体的实现步骤，我会分几个步骤进行说明。

### 数据格式的说明

核心的数据是从微信读书云端读取书籍中的“划线/评论”数据。我所关心的每条数据包含以下字段：
- `book_title`: 书籍的标题。
- `chapter_title`: 章节的标题。
- `content`: 划线的内容。
- `timestamp`: 划线的时间戳，表示划线的创建时间。其中，格式为 `YYYY-MM-DD HH:MM:SS`。
- `note`: 用户对划线的评论或笔记内容。

读取这些数据后，我将把它们存储在一个列表中，每条数据将以字典的形式表示，例如：
```python
{
    "book_title": "书籍标题",
    "chapter_title": "章节标题",
    "content": "划线内容",
    "timestamp": "2024-06-01 12:00:00",
    "note": "用户评论或笔记"
}
```

### 实现 weread.py 文件（第一部分）
我将创建一个名为 `weread.py` 的 Python 文件，并在其中实现一个类 `WeReadAPI`，该类将包含以下方法，同时下面的方法获取的划线和评论都是我自己的划线和评论：
1. `__init__(self)`: 初始化方法，从环境变量中获取默认的 API 密钥用于以后使用。
2. `fetch_highlights(self, book_id)`: 该方法将根据提供的 `book_id` 调用微信读书的 API，获取该书籍的划线和评论数据，并返回一个包含上述字段的列表。要求：
   - 处理 API 请求的异常情况，如网络错误、无效的书籍 ID 等。
   - 对于同一划线对应的多条评论，确保每条评论都能被正确地关联到对应的划线，并且将多条评论合并为一个列表，存储在 `note` 字段中。
   - 如果划线还对应着评论，那么将划线和评论数据合并为一个字典，并将其添加到返回的列表中。也就是避免重复的划线数据，只保留一条划线，并将所有评论合并到 `note` 字段中。当然，合并尽量准确，不确定的就还作为单独记录存在。  
   - 要求：不要漏掉任何划线和评论。 
   - 排序要求：首先按照书籍章节的顺序排序；其次，章节内按照划线评论的位置排序。总结一下：就是按照书籍内容的顺序排序。【注意：不排序和排序的记录数要一致。这是一条可借鉴的建议：因为排序改动引入的回归：为了给独立评论排序，我把它们的章节和位置也保留在记录中；但后续评论匹配时，会把这些独立评论也当成“划线”候选。若两条评论的章节、位置或摘要相同，后一条就可能被合并到前一条的 note 里，导致独立记录数变少。”】
3. `fetch_all_books(self, filename)`: 该方法将调用微信读书的 API，获取用户所有书籍的列表，并返回一个包含书籍 ID 和标题的列表,保存到提供的文件中,每行包括书籍名称、书籍ID、阅读时间。书籍的顺序按照读书的顺序由近到远排列，阅读时间格式化一下便于阅读。
4. `fetch_hightlights_by_ids(self, book_ids)`: 该方法将根据参数book_ids提供的书籍ID列表，调用微信读书的 API，获取对应的划线和评论数据，顺序只要求同一本书的划线和评论都在一块即可，最后返回一个包含上述字段的列表。可以调用`fetch_highlights`方法或者不调用，采用合理方案即可。
5. `save_to_json(self, highlights, filename)`: 该方法将接收到的划线数据列表保存为 JSON 文件，文件名由参数 `filename` 指定。在每个json数据元素中，添加一列“source”固定为“weread”。
6. `load_from_json(self, filename)`: 该方法将从指定的 JSON 文件中加载划线数据，并返回一个列表。
7. `filter_highlights_by_date(self, highlights, start_date, end_date)`: 该方法将根据提供的起始日期和结束日期过滤划线数据，返回符合条件的划线列表。
8. `getAll_highlights(self)`：该方法得到所有的划线和评论数据,返回列表。
9. `export_to_md(self, highlights, filename)`: 该方法将接收到的划线数据列表导出为markdown文件，文件名由参数 `filename` 指定。
10. `get_book_id_by_title(self, title)`: 该方法将根据书籍标题获取对应的书籍ID，返回书籍ID。
11. `fetch_books_from_archive(self, archive_name)`: 该方法将书架中指定的分组中获取书籍列表，并返回一个包含书籍 ID 和标题的列表。
12. `fetch_all_archives(self)`: 该方法将调用微信读书的 API，获取用户书架中的分组，并返回一个包含书单名称和书籍 ID 的列表。

## 创建 weread_test.py 文件（第二部分）

#### 实现增量导出划线和评论 

好的，下面我重新叙述一下我的要求，你看是否可以实现。但是，①请先叙述一下思路；②不要改写代码：
1. 我的目标是能够导出所有的划线和评论，但是不需要每次都导出全部的内容，这样耗时。我需要每次可以增量导出；
2. 我看你上次实现增量导出的实现是按照书籍进行的。我导出的记录不要求任何顺序，所以如果能够有类似“能分页导出所有划线和评论”等接口，就不用按书籍进行增量导出。当然，如果只能按照书籍才能，那就按照书籍进行增量操出。
3. 这个过程直接导出为json文件即可，导出的文件和规则你定即可


**增加的接口**

`export_incremental_highlights(self,filename, state_filename)`  每次调用该接口时，都会从微信读书云端获取所有的划线和评论数据，并与上次导出的数据进行比较，只导出新增的划线和评论数据到指定的json文件中。导出的划线和评论文件“all_highlights_incremental.json”，记录每本书状态的文件 “all_highlights_incremental_state.json”。

## 创建 kindle.py 文件

本部分将主要实现一个名为 `kindle.py` 的 Python 文件，该文件将包含处理kindle高亮文件内容相关的API功能。在文件中实现一个类 `KindleAPI`，该类将实现的内容在下面说明。

### 数据来源的格式说明 


```
---
kindle-bookId: '11990'
kindle-title: 重启AI职业转型 (杨述)  (2026)
kindle-author: 杨述
kindle-highlightsCount: 1
---
# 重启AI职业转型
## Metadata
* Author: 杨述

## Highlights

他把资本主义描述为“创造性破坏的永恒风暴”。每一次技术革命都是一场风暴——先摧毁，再重建。短期看到的是失业、恐慌、倒闭；长期看到的是更多工作、更高生活水平、更丰富的可能性。  ^ref-6302

---
别被宏大叙事裹挟，先看几个冷静的数据。  ^ref-10834
> 别高估当前的现实

---
老陈是作者认识的最好的程序员之一。  ^ref-61590
> Diyyh
fgghhh
是否在的生活

---
```

此接口从`*.md` 文件中读取kindle高亮内容，源文件的数据格式如下，核心的功能是从文件中读取每条高亮内容，并将其解析为和WeReadAPI接口中输出的json格式一致的字典列表。源文件的格式说明及要求：

1. 文件的最开始前几行为markdown文件的文件属性，要求文件属性中必须包含“kindle-bookId”，否则此文件不符合格式要求。
2. 二级标题 `## Highlights`以下为提取记录的开始标记；
3. 每条记录以一个空行和接着内容为`---`的行结束。

每条记录的提取对应关系如下：
1. 一级标题 `# 重启AI职业转型`对应每个json数据元素的“book_title”
2. 每个json数据元素的“timestamp”为 开始提取的当前时间，格式为“2026-09-10 21:09:12”
3. 每个数据元素的“chapter_title”固定为“default”

形式如下的记录，那么去除记录结束标志的内容对应每个json数据元素的“content”
```
他把资本主义描述为“创造性破坏的永恒风暴”。每一次技术革命都是一场风暴——先摧毁，再重建。短期看到的是失业、恐慌、倒闭；长期看到的是更多工作、更高生活水平、更丰富的可能性。  ^ref-6302

---
```

形式如下的记录，那么`>`后面的内容到记录结束标志之间对应json数据元素的“note”。注意，如果`>`后面存在多行，每行作为note数组中的一个元素。
```
老陈是作者认识的最好的程序员之一。  ^ref-61590
> Diyyh
fgghhh
是否在的生活

---
```

### 实现的功能 

1. `parse_kindle_md(self, filename)`: 该方法将从指定的 Kindle 高亮 Markdown 文件中解析出高亮内容，并返回一个包含上述字段的列表。
2. `save_to_json(self, highlights, filename)`: 该方法将接收到的高亮数据列表保存为 JSON 文件，文件名由参数 `filename` 指定。在每个json数据元素中，添加一列“source”固定为“kindle”。
3. `parse_kindle_mds(self, filenames)`: 该方法将从指定的多个 Kindle 高亮 Markdown 文件列表中解析出高亮内容，并返回一个包含上述字段的列表。

## 创建 lua.py 文件

本部分将主要实现一个名为 `lua.py` 的 Python 文件，该文件将包含处理lua脚本中划线和评论内容的相关API代码。在文件中实现一个类 `LuaAPI`，该类将实现的内容在下面说明。

### 数据来源的格式说明 

#### 我提供的lua脚本中划线和评论内容的格式如下：

我提供的的lua脚本中的内如如下：
```
-- /mnt/us/mybooks/走出帝制：从晚清到民国的历史回望 (秦晖) (2015).sdr/metadata.epub.lua
return {
    ["annotations"] = {
        [1] = {
            ["chapter"] = "第十章 民族主义的实践：中国“站起来了”的历程",
            ["color"] = "gray",
            ["datetime"] = "2026-11-04 21:07:04",
            ["datetime_updated"] = "2026-11-04 21:10:42",
            ["drawer"] = "lighten",
            ["note"] = "的确，看问题不能非黑即白",
            ["page"] = "/body/DocFragment[74]/body/p[22]/text().0",
            ["pageno"] = 441,
            ["pos0"] = "/body/DocFragment[74]/body/p[22]/text().0",
            ["pos1"] = "/body/DocFragment[74]/body/p[22]/text().64",
            ["text"] = "晚清的“被动开放”之屈辱和不平等，在于“被动”，而不在于“开放”。我们谴责用炮舰轰开我国国门的侵略者，却不必欣赏清朝的闭关锁国。",
        },
        [2] = {
            ["chapter"] = "第十一章 “半殖民地”状态的终结：再谈中国“站起来了”的历程",
            ["color"] = "gray",
            ["datetime"] = "2026-11-04 21:16:11",
            ["datetime_updated"] = "2026-11-04 21:21:20",
            ["drawer"] = "lighten",
            ["note"] = "事实和具有意义有时并不一致，所以常常有“曲线救国”之说。正确很难定义，但还是能够区分的",
            ["page"] = "/body/DocFragment[76]/body/p[9]/text().36",
            ["pageno"] = 448,
            ["pos0"] = "/body/DocFragment[76]/body/p[9]/text().36",
            ["pos1"] = "/body/DocFragment[76]/body/p[11]/text().24",
            ["text"] = "事实上，晚清以来，西方列强的对华影响一直就是两面的：一方面，给我们带来耻辱和压迫；另一方面，近代以来中国的许多进步，也确实是迫于外力。\
今天看来，别人逼着我们进步，当然让我们很不爽。但是扛着这些压力，坚决不改革（如同庚子时的慈禧），难道就很爽吗？所以，对这些进步，应该秉持谭嗣同的态度：压迫要抗争，改革更要主动，“华人不自为之，其祸可胜言哉！”\
民国时期的外交，就是一面抵抗外侮，一面推进改革。",
        },
    },
    ["cache_file_path"] = "./cache/cr3cache/_2015_.epub_noname.38742326.1.cr3",
    ["config_panel_index"] = 3,
    ["copt_b_page_margin"] = 15,
}
```

#### 从lua脚本文件提取划线和评论内容的规则如下

1. 从lua文件的第一行 `-- /mnt/us/mybooks/走出帝制：从晚清到民国的历史回望 (秦晖) (2015).sdr/metadata.epub.lua` ，提取 book_title 字段的值，即在两个`/`之间"走出帝制：从晚清到民国的历史回望 (秦晖) (2015).sdr"的部分，去掉后缀`.sdr`，得到书籍标题。在读取lua文件时，第一行的格式必须符合要求，否则提示格式错误信息！

2. 将 “["annotations"]” 中的数据提取如下：

```
[
    {
        "book_title": "走出帝制：从晚清到民国的历史回望 (秦晖) (2015)",
        "chapter_title": "第十章 民族主义的实践：中国“站起来了”的历程",
        "timestamp": "2026-11-04 21:07:04",
        "note": "的确，看问题不能非黑即白",
        "content": "晚清的“被动开放”之屈辱和不平等，在于“被动”，而不在于“开放”。我们谴责用炮舰轰开我国国门的侵略者，却不必欣赏清朝的闭关锁国。",
    },
    {
        "book_title": "走出帝制：从晚清到民国的历史回望 (秦晖) (2015)",
        "chapter_title": "第十一章 “半殖民地”状态的终结：再谈中国“站起来了”的历程",
        "timestamp": "2026-11-04 21:16:11",
        "note": "事实和具有意义有时并不一致，所以常常有“曲线救国”之说。正确很难定义，但还是能够区分的",
        "content": "事实上，晚清以来，西方列强的对华影响一直就是两面的：一方面，给我们带来耻辱和压迫；另一方面，近代以来中国的许多进步，也确实是迫于外力。\
今天看来，别人逼着我们进步，当然让我们很不爽。但是扛着这些压力，坚决不改革（如同庚子时的慈禧），难道就很爽吗？所以，对这些进步，应该秉持谭嗣同的态度：压迫要抗争，改革更要主动，“华人不自为之，其祸可胜言哉！”\
民国时期的外交，就是一面抵抗外侮，一面推进改革。",
    },
]
```

其中 "chapter_title" 字段的值为 "chapter" 字段的值，"timestamp" 字段的值为 "datetime" 字段的值，"note" 字段的值为 "note" 字段的值，"content" 字段的值为 "text" 字段的值，"book_title" 字段的值为从lua文件第一行提取的书籍标题。

说明：① “content”字段的值中的`\`表示换行符，请替换为正常的换行符。 ② “note”字段的值中的`\`表示换行符，每行作为一个元素添加到note数组中。

#### 实现的功能

1. `parse_lua_file(self, filename)`: 该方法将从指定的 Lua 文件中解析出划线和评论内容，并返回一个包含上述字段的列表。
2. `save_to_json(self, highlights, filename)`: 该方法将接收到的划线数据列表保存为 JSON 文件，文件名由参数 `filename` 指定。在每个json数据元素中，添加一列“source”固定为“lua”。
3. `parse_lua_files(self, filenames)`: 该方法将从指定的多个 Lua 文件列表中解析出划线和评论内容，并返回一个包含上述字段的列表。


## 更改json文件的格式


1. 在 WeReadAPI 接口中，`save_to_json` 方法保存的json文件格式为一系列数组组成的json文件。现在我希望将其更改为如下格式，以便于后续处理和使用：
```json
{
    "version": "1.0",
    "length": 2,
    "highlights": [
        {
            "book_title": "书籍标题",
            "chapter_title": "章节标题",
            "content": "划线内容",
            "timestamp": "2024-06-01 12:00:00",
            "note": ["用户评论或笔记"]
        },
        {
            "book_title": "书籍标题2",
            "chapter_title": "章节标题2",
            "content": "划线内容2",
            "timestamp": "2024-06-01 12:00:00",
            "note": ["用户评论或笔记2"]
        }
    ]
}
```

2. 其中，version字段表示json文件的版本号，highlights字段是一个数组，包含所有的划线和评论数据。每条划线和评论数据仍然是一个字典，包含书籍标题、章节标题、划线内容、时间戳和评论内容等字段。vsersion字段的值来源于 WeReadAPI 类中的 JSON_VERSION 属性，当前值为 "1.0"。

3. 对应加载json文件的load_from_json方法也需要进行相应的修改，以便能够正确地读取新的json文件格式，并返回一个包含划线和评论数据的列表。增加一个参数 `version`，用于指定要加载的json文件的版本号。如果不指定，则默认加载JSON_VERSION属性指定的版本号。如果指定的版本号与JSON_VERSION属性不一致，则抛出异常，提示不支持的版本号。

4. LuaAPI 类中的 `save_to_json` 方法也需要进行相应的修改，以便能够保存新的json文件格式。版本号的值来源于 LuaAPI 类中的 JSON_VERSION 属性，当前值为 "1.0"。

5. KindleAPI 类中的 `save_to_json` 方法也需要进行相应的修改，以便能够保存新的json文件格式。版本号的值来源于 KindleAPI 类中的 JSON_VERSION 属性，当前值为 "1.0"。

## tools.py

在tools.py的接口 ToolsAPI 中编写一个过程，用于从sqlite数据库中读取数据，并根据指定的条件打印出未同步的信息。具体要求如下：
1. 调用 _select_file 过程从data目录下选择的sqlite数据库，比如：“state.sqlite”
2. 对于数据库的操作，下面我就用data目录下的sqlite数据库“state.sqlite”为例，我要对其中的几个表进行操作，根据我提出的条件将对应的记录按照要求打印出来。具体要求如下：

### annotations表
对于annotations表，查找REMOTE_ID列为null，DELETED列为0的记录，然后将对应BOOK_ID和DATA列的数据直接打印出来，打印格式如下：
```
发现annotations表中未同步的划线和评论记录：
BOOK_ID: <BOOK_ID的值>
DATA: <DATA的值>
----------------

```

### reviews表
对于reviews表，查找REMOTE_ID列为null，DELETED列为0的记录，然后将对应BOOK_ID和DATA列的数据直接打印出来，打印格式如下：
```
发现reviews表中未同步的划线和评论记录：
BOOK_ID: <BOOK_ID的值>
DATA: <DATA的值>
----------------

```

### outbox表
对于outbox表，STATE列不是"confirmed"，列出DATA,打印格式如下：
```
发现outbox表中未同步的划线和评论记录：
DATA: <DATA的值>
----------------

```

### positions表
对于positions表，DATA列中包含了字典类型数据，示例如下：
```
{
    "bookVersion":1656119032,
    "chapterUid":10,
    "mapping":"local-only",
    "file":"./wereader-cloud/fadbc697193928d1168d0482/0c70ce7e27c6c985363515be/7089169423008123eb0a10d1.epub",
    "updated":1795771127,"xp":"/body/DocFragment/body/h1/span[1]/span/text().0",
    "chapterIdx":10,"dom_version":20240114
}
```

每条记录的字段可能有差异，但是查找包含字段“mapping”且值为“local-only”的记录，然后将对应BOOK_ID、SLOT和DATA列的数据直接打印出来，打印格式如下：
```
发现positions表中未同步的划线和评论记录：
BOOK_ID: <BOOK_ID的值> 
SLOT: <SLOT的值>
DATA: <DATA的值>
----------------

```


