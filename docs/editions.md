# 从导出到成书

同一个仓库包含 [Agent Skill](../SKILL.md) 和 `chat_yearbook` Python 包。用 Skill 时，智能体按指南取材、写作、调用脚本。也可以自己当作者，按下列步骤编辑书稿。命令在仓库根目录执行，脚本可用绝对路径从别处运行。下例只用虚构对话。

## 五分钟走一遍

```sh
python3 scripts/chapters.py inspect chat_yearbook/samples/duo.jsonl
python3 scripts/chapters.py prepare chat_yearbook/samples/duo.jsonl --mode couple -o out/draft
python3 scripts/chapters.py scenes chat_yearbook/samples/duo.jsonl --config out/draft/book.json --at 22 --show-text
python3 scripts/chapters.py read chat_yearbook/samples/duo.jsonl --config out/draft/book.json --limit 2
```

`prepare` 生成两个工作文件。`leads.json` 提供分年、分人、引用方向和话题分组的切入位置。`book.json` 是绑定本次输入的空书稿。两份文件初始均不含消息正文。工作目录和成品目录要分开，使用新路径或内容完全相同的旧路径。对私人记录，把所有路径改到仓库之外。

真实使用时，智能体或作者要把读到的故事写进刚生成的 `book.json`。这个演示可直接使用与同一份数据配套的[现成书稿](../chat_yearbook/samples/couple.book.json)。

```sh
python3 scripts/chapters.py verify chat_yearbook/samples/duo.jsonl --config chat_yearbook/samples/couple.book.json --strict
python3 scripts/chapters.py build chat_yearbook/samples/duo.jsonl --config chat_yearbook/samples/couple.book.json --strict --include-quotes -o out/finished
```

打开 `out/finished/index.html`。六篇故事引用 36 个不同的证据位置，选出 30 条不同的原句。多个篇章可以用到同一句。去掉 `--include-quotes`，另选一个输出目录，就能得到只有叙述与统计的版本。换成 `--html-quotes` 可只在网页摘录。两个参数互斥。

## 选输入、找段落

- 看[导入约定](formats.md)和 `inspect` 返回的 `kind`、`first`、`last`、`skipped`、`duplicates`、`unmatched`。默认 UTC+08:00，P 编号按整份输入的首次发言顺序分配。聊天软件的文件行号不等于消息位置。
- `prepare --mode couple|friendship|group` 设置模板。双人默认好友，群聊自动使用群聊版。只有两位发言人的群聊要在输入中保留 `conversation_type`。`--since` 与 `--until` 都含当天，默认全时段。`read` 和 `scenes` 建议沿用 `--config`，避免误读范围外的上下文。
- `--clusters 4` 是默认设置。`0` 跳过聚类，适合先快速检查大文件。聚类只提供代表编号，可能跳过过短的片段。`--model-dir` 需自行准备可信的本地 [ONNX 编码器](reading.md#可选的本地向量检索)。这些模型用来检索，不生成文字。
- `read` 和 `scenes` 可在 `--config` 下使用 `--progress work/progress.json`，记录输出过的正文片段。`--unseen` 在选取结果时跳过这些片段。`progress <输入文件> --config work/book.json --progress work/progress.json` 核对输出范围与书稿证据。统计范围始终以书稿为准。
- `read` 按顺序输出完整片段。下一页传 `--after` 加上前一页的 `next_after` 值，返回 `null` 即结束。`--person` 筛选该成员出现过的片段，保留其他人的接话。`--limit` 每次 1 至 30 段。`read --positions 8 22 38` 可另外一次定位 1 至 30 个位置，合并同段，按时间排序，不与 `--after` 或 `--person` 混用。
- `scenes` 支持 `--query` 检索、`--similar` 以某条所在段落找相似材料、`--at` 定位上下文。`--pair P1 P2` 筛选同段发言，加 `--quoted` 则要求双方之间至少有一个明确引用，原句可在更早的段落里。`links` 的每项按“引用位置、原句位置”排列。
- `read`、`scenes`、`verify` 只有加 `--show-text` 才把原文打印到当前终端。`verify --show-text` 会把每篇解读和所用消息并列输出。注意屏幕、终端日志和智能体上下文。[完整取材指南](../references/storytelling.md)

## 书稿字段

在空书稿上改，保留 `source_sha256`。摘要绑定排序去重后的记录。即使只追加了消息，也要用新输入重新生成草稿并核对位置。不要直接更换摘要。

| 字段 | 写法 |
| --- | --- |
| `mode`、`since`、`until` | 模板与日期范围。日期用 `YYYY-MM-DD` 或空字符串。 |
| `title`、`subtitle` | 标题至多 80 字，副题至多 180 字，可留空。书名会出现在 PDF 和每张 PNG 上。 |
| `aliases` | P 编号到显示名的映射，单个称呼最多 24 字，忽略大小写后不可重复。只替换发言标签，原句里出现的名字保持原样。 |
| `terms` | 最多 24 个候选词，每个至多 40 字。图里显示前 6 个。没有命中时改看文字长度分布。 |
| `term_exclusions` | 从包含匹配的词到易混长词列表的映射。每个词至多列 24 个更长字串，每个不超过 80 字。只剔除这些长词内的命中。不可与该词的整条匹配合用。 |
| `exact_terms` | `terms` 的无重复子集，忽略消息首尾空白后按整条匹配。其他词按包含统计。匹配均不区分大小写。 |
| `readings` | 按成品顺序排列的篇章数组。每篇有单行 `title`、`body` 和 `lines`。标题最多 80 字，正文最多 2,000 字。 |
| `kind` | `year` 只含同一年的证据，`change` 至少两个日期，`profile` 一位人物，`pair` 两位人物，`moment` 一个瞬间，默认 `story`。 |
| `people` | 重点人物编号数组。人物小传和两人故事必填，所有指定的人都要在本篇证据中实际发言。其他篇章可留空，筛选时按证据作者匹配。 |
| `lines` | 从 1 开始的 `pos` 数组，递增、无重复，每篇 1 至 48 个，必须在选定日期内。 |
| `beats` | 可选。每篇最多 8 个场景。每项为 `{"at": 22, "body": "…"}`，位置来自本篇 `lines` 且逐项递增，正文最多 400 字。场景日期取自该位置，展示的原句按场景分组。 |
| `plate` | 可选。`{"page": 4, "caption": "…"}`。同一篇只能对应一页，每个页码全书最多用一次。1 至 9 页，短文上限 72 字。 |
| `quotes` | 允许展示的 `lines` 子集，递增、无重复。新书稿省略或设为 `[]` 均不摘录。兼容旧版无 `mode` 的配置，省略时沿用全部 `lines`。必须显式加 `--html-quotes` 或 `--include-quotes` 才展示。 |

`verify` 会给出选词匹配检查 `term_audit`、无证据的月份和两人故事中的引用方向。可用 `read --highlights 2024 --spread --limit 12` 选读各月，`read --track 1` 追踪书稿里第一个词，`read --positions 8 22 --context` 取相邻片段和指定位置间的时间差。[用法与例子](../references/storytelling.md)

`verify` 校验输入摘要、日期、人物、引用编号、重复篇章等。`--strict` 还要求有篇章、覆盖每个有记录年份、有多人时至少出现两位证据作者。跨天双人书须有变化篇。群聊须有小传，多人群聊还须有两人故事。`unprofiled` 列出尚未写小传的成员，`pairs_without_replies` 指出证据里缺少双方直接引用的组合。这些提示不自动判错。`year_pieces` 给出各年年记篇数，`cross_year_pieces` 列跨年篇号，`single_day_portraits` 列主角只有一天证据的小传。小传人数不超过 16 时，`unwritten_pairs` 列出小传人物中尚未合写的组合。`chart_plan` 预告全期九图标题和统计值，`story_pages` 是已有选文的页码。通过校验也要回看上下文，确认文字含义。[群聊示例](../chat_yearbook/samples/group.book.json)

## 成品

`build` 可独立运行，无书稿时只生成统计版。网页显示全部年份，也能选择具体年份重算指标。跨年章节会随着相关年份出现，保留其他年份的上下文。单年数据不展示跨年控件。群聊人物统计栏列发言最多的 12 人，故事里可以筛选全部有发言的成员。[指标和分母](methods.md)

| 文件 | 用途 |
| --- | --- |
| `index.html` | 单文件，内置 CSS、JS、SVG，不加载网络资源。可离线打开或单独放在有访问控制的静态站点。生成图册时网页也会内嵌九张高清图。 |
| `report.md`、`figures/*.svg` | 可编辑的正文和 9 张矢量图。移动 Markdown 时一起复制相邻图目录。 |
| `png/*.png`、`contact.png`、`plates.zip` | 加 `--album` 生成 9 张 3:4 图片、预览拼图和仅包含这 9 张图片的 ZIP。 |
| `album.pdf` | 加 `--album` 生成带书签的 9 页图册，逐页嵌图，正文不可搜索。长篇故事请读 HTML。 |

想让每页多一段故事，选好有根据的 `plate` 后把 `build --album` 换成 `build --story-album`。上图的篇名过长时缩到 17 字，未选文的页保留旁注。`--html-quotes` 只影响网页，`--include-quotes` 同时影响网页和 Markdown。回执 `included_quotes` 是网页摘录的不同消息数，`markdown_quotes` 是 Markdown 对应的数量。回读、分享原句、分享故事短文的范围应分别核对。

```sh
python3 scripts/chapters.py build chat_yearbook/samples/group.jsonl --config chat_yearbook/samples/group.book.json --strict --story-album -o out/stories
```

图册建议使用 Python 3.12。用 `python -m pip install '.[album]'` 安装出图依赖，执行 `python -m playwright install chromium`，或将 `CHAPTERS_BROWSER` 指向本机 Chromium 系浏览器可执行文件。Linux 需安装中文字体，如 `fonts-noto-cjk`。浏览器、字体版本可能影响换行或 PNG 字节。网页和 SVG 无需这些依赖。详细操作见[出图说明](../references/visualization.md)。

## 升级与兼容

- 从 Git 安装 Skill 后，在该目录内执行 `git pull --ff-only` 可更新。保留自己的书稿在私有目录里。安装 wheel 只提供 Python 库和命令行，使用 Agent Skill 请安装整个仓库或解压独立 Skill 包。
- 安装包后可运行 `chats-to-chapters` 或旧命令 `chat-yearbook`。原有 `demo`、`init`、`analyze`、`scenes` 和 `from chat_yearbook import analyze, load` 仍可用。旧版 `analyze` 产生 `metrics.json`、CSV、静态基础报告和图表。新书稿请用 `build`。
- `showcase` 是用已经写好的三份书稿演示完整流程。`--mode` 可只选其中一册。编写新的数据适配器或指标见 [Python 示例](../examples/extension.py)。
