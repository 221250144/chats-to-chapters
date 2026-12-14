# Chats to Chapters · 聊以成书

**聊着聊着，就成了一本书。**

Turn everyday conversations into chapters of your life.

一个把聊天记录写成互动纪念册的开源 Agent Skill。给它一份已经导出的私聊或群聊，智能体回读对话，写下几年里变过的习惯、只有彼此懂的玩笑，或一群人怎样把一件事做成。Python 负责计算、核对引文和排版。

**聊天还在手机或电脑上？**　[从手机迁移](docs/export.md#把手机记录带到电脑) · [导出 QQ 好友和群聊](docs/export.md#导出-qq) · [导出微信选段](docs/export.md#导出微信) · [检查文件](docs/export.md#检查文件)

## 三本真实手记

![脱敏后的三册手机封面，分别讲谁先开口、笑声的长度和群里最健谈的两个人](docs/preview/real-covers.png)

**[翻看六张内页](docs/gallery.md)**　·　[情侣篇](docs/gallery.md#情侣篇)　·　[好友篇](docs/gallery.md#好友篇)　·　[群聊篇](docs/gallery.md#群聊篇)

三本手记都按真实聊天单独选题、写作和排版。截图保留了图表，人物用化名，年月改为相对时间，部分数字取整，原话和私人链接已移除。想看当前 Skill 的默认效果，可以打开下面的虚构样书。

## 三本可以试读的样书

| 打开虚构样书 | 里面写了什么 | 对照材料 |
| --- | --- | --- |
| [情侣 · 等下一班船](examples/books/couple.html) | 约好早上六点赶船。两年后，出发时间改成了十点半。 | [53 条对话](chat_yearbook/samples/duo.jsonl) · [6 篇书稿](chat_yearbook/samples/couple.book.json) |
| [好友 · 路灯下见](examples/books/friendship.html) | 第一次见面认错了一棵树。后来再见时，碰头地点只要说四个字。 | [45 条对话](chat_yearbook/samples/friendship.jsonl) · [6 篇书稿](chat_yearbook/samples/friendship.json) |
| [群聊 · 旧书摊的三个春天](examples/books/group.html) | 四个人轮班摆摊，一张交接表改了又改。可以按成员和搭档翻读。 | [60 条对话](chat_yearbook/samples/group.jsonl) · [14 篇书稿](chat_yearbook/samples/group.book.json) |

在 GitHub 打开 HTML 文件后点 **Download raw file**，下载到本机用浏览器打开。页面内置插画、图表和交互，无需启动服务器。三本样书的人物和对话均为虚构。[预览样书封面](docs/preview/editions.png)

## 装进 Codex

需要 Git 和 Python 3.9 或更高版本。这个仓库本身就是一份 Skill，脚本和模板一起安装。按 [Codex 的用户级 Skill 目录约定](https://developers.openai.com/codex/skills/)，在 macOS 或 Linux 上执行以下命令。

```sh
mkdir -p "$HOME/.agents/skills"
git clone https://github.com/221250144/chats-to-chapters.git "$HOME/.agents/skills/chats-to-chapters"
```

Windows PowerShell 可以使用 `git clone https://github.com/221250144/chats-to-chapters.git "$HOME/.agents/skills/chats-to-chapters"`。打开新会话，如未发现该 Skill，重启 Codex。其他支持 [SKILL.md](SKILL.md) 的智能体可按其安装方式使用本仓库根目录。

也可以从 [Actions](https://github.com/221250144/chats-to-chapters/actions/workflows/ci.yml) 中通过检查的 main 推送下载 `chats-to-chapters-skill.zip`，将整个文件夹解压到用户的 skills 目录。构建产物保存 30 天。

还没拿到文件，可以先问导出方法。

> $chats-to-chapters 我的旧消息在安卓手机上，电脑是 Mac。怎样导出 QQ 和微信？先教我拿到文件并检查日期和人数，暂时不用读原文。

已有文件，并允许当前智能体阅读这些聊天内容时，可以直接告诉它想做什么。

> $chats-to-chapters 请用附件里的好友聊天记录做一本纪念册。覆盖所有年份，找找那些隔了很久又被接上的玩笑。两个人叫小南和阿北，成品不放原话。给我能直接打开的网页和九张图。

> $chats-to-chapters 读这份群聊导出，写每个人实际做过的事，再看看哪几对朋友常搭档。可以在私有网页里保留少量原句，另做九页 PDF。

智能体根据 [写作指南](references/storytelling.md) 完成选材、写稿和复核。无需额外配置模型密钥。不指定关系时，双人聊天用好友模板。只有明确指明情侣时才采用情侣版。

## 先用虚构对话试一次

在仓库根目录运行。基础版只用 Python 标准库。

```sh
python3 scripts/chapters.py showcase -o out/books
```

双击 `out/books/couple/index.html`、`out/books/friendship/index.html` 或 `out/books/group/index.html`。从篇目进入故事，或点日历里有故事的日期，跳回那一天。可以对比两年的月度分布，也能选一段时间，与其余日子比较。在「这些话，后来还说吗」里选一个字眼和一个人，对比各年用法，点带箭头的年份读相关故事。手机上可按月选日期，点「放大查阅」看图表细节。

| 书里的九张图 | 各自会讲什么 |
| --- | --- |
| 情侣 | 谁先开口、谁收尾、聊到几点、同一句话何时出现在两个人的聊天里 |
| 好友 | 没有记录的日子前后、发言份额的变化、两位朋友各自用了哪些词 |
| 群聊 | 最热闹的一小时、谁在同一天发言、谁明确引用过谁。人物下方可翻看双人故事 |

图表会随数据变化。比如没有引用信息的 CSV 会换用其他图。双人之间连续发言，只计算相邻消息的时间差。

要生成高清九图和 PDF，可在独立环境里安装可选依赖。需要可用的中文字体。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install '.[album]'
.venv/bin/python -m playwright install chromium
.venv/bin/python scripts/chapters.py showcase --mode group --album -o out/with-album
```

![旧书摊样书的九张竖版图，包含日历、年度、时段、首尾句、引用与共同话题](docs/preview/album.png)

图册包含 9 张 1800 × 2400 的 PNG、九宫格、图片压缩包和 9 页 PDF。在带图册的 HTML 里点「翻阅全册九图」，可以翻页和保存高清图片。网页可单独复制。

三本样书的 `showcase --album` 使用审核过的虚构故事图注。给自己的书出图时，`build --album` 只配统计旁注。`build --story-album` 会把作者选定的篇名和小故事排进图册。两者都不会自动加入原句。仅在网页上展示获准的摘录，用 `--html-quotes`。[查看图册写法](references/visualization.md)

## 换成自己的记录

先看[消息导出指南](docs/export.md)。每个会话单独做一本书，项目不登录聊天软件，也不读取加密数据库。

| 消息来源 | 可以直接用的文件 |
| --- | --- |
| [QQ 好友或群聊](docs/export.md#导出-qq) | QQ Chat Exporter 普通单文件 JSON 或 QQ 文字 JSONL。多份普通 JSON 可用 [`extract-qq`](docs/export.md#多个会话只保留文字) 分开保存文字 |
| [Mac 微信合并转发](docs/export.md#导出微信) | 选段的原始 ZIP 或其中的 `聊天记录.txt`，时间只到分钟 |
| [其他来源](docs/formats.md) | 通用 JSON、JSONL、CSV 或 ChatLab 0.0.2 的文字子集 |

命令行也能独立运行。将私人文件放在仓库之外。

```sh
python3 scripts/chapters.py inspect ../private/chat.jsonl
python3 scripts/chapters.py build ../private/chat.jsonl -o ../private/stats
```

`build` 单独运行会生成带图表和统计旁注的网页。要加入故事，由 Skill 或作者在 `prepare` 生成的书稿里写好解读，再执行 `verify` 和 `build --config`。`showcase` 使用已写好的虚构书稿。三条路径共用同一套排版和校验。详见[从导出到成书](docs/editions.md)。

**隐私。** Python 分析和排版在本机执行。让远程智能体回读时，原文会进入该智能体的上下文。只需本地统计时直接使用命令行，不附加原始文件给远程模型。网页默认不嵌入原句。代称、故事、日期和图表仍可能识别个人，分享前请检查内容和参与者授权。[数据边界](SECURITY.md)

## 数字之外，怎么写出故事

虚构的旧书摊群里，海盐和潮汐各引用了对方 5 次。回到交接表的两段对话，才看清分工换过一次。

> 2024 · 潮汐　有退书的位置吗<br>
> 2024 · 海盐　漏了，加一列
>
> 2025 · 海盐　交接表也得改，不能只记卖出去的<br>
> 2025 · 潮汐　我画了个交换栏，等会发过来

去年潮汐提问，海盐补表。今年海盐刚想到缺口，潮汐已经把那一栏画好了。这就是群聊样书里《交接表上的来回》的来处。

```sh
python3 scripts/chapters.py scenes chat_yearbook/samples/group.jsonl --pair P2 P3 --quoted --one-per-year
python3 scripts/chapters.py read chat_yearbook/samples/group.jsonl --positions 34 45 --show-text
```

遇到多年记录，可以每月选读一段，再从一条线索追到别的年份。例如，样书中相机的几次出场，能通过篇章对应的日期串起来。

```sh
python3 scripts/chapters.py read chat_yearbook/samples/duo.jsonl --config chat_yearbook/samples/couple.book.json --highlights 2024 --spread --limit 12 --show-text
python3 scripts/chapters.py read chat_yearbook/samples/duo.jsonl --config chat_yearbook/samples/couple.book.json --positions 8 22 38 --context --show-text
```

即使想不起当年的关键词，`prepare` 也会在 `leads.json` 的 `callbacks` 里配对相隔至少 30 天、用词相近的片段。作者可以从两端读起，看看后来的玩笑从哪里来。

给 `read`、`scenes` 同时加上 `--config` 和 `--progress` 可以记录已经输出的片段。`--unseen` 会跳过这些片段。用 `progress` 查看覆盖了多少条文字、多少个月、哪些书稿证据还需要回读。进度文件存放在私人工作区，不写入聊天正文。

`--show-text` 会把原文打印到当前终端。只在允许当前环境阅读原文时使用。更多方法见[如何选读、追踪和核实](references/storytelling.md)。

## 改进项目

| 想做的事 | 从这里开始 |
| --- | --- |
| 调整智能体的写法 | [Skill](SKILL.md) · [情侣](references/couple.md) · [好友](references/friendship.md) · [群聊](references/group.md) |
| 写新读取器或统计量 | [字段规范](docs/formats.md) · [Python 扩展示例](examples/extension.py) · [指标说明](docs/methods.md) |
| 找跨年材料 | [本地检索与可选 ONNX 模型](docs/reading.md) · [话题分组](chat_yearbook/discovery.py) |
| 调整书页与图册 | [交互网页](chat_yearbook/edition.py) · [版式和插画](chat_yearbook/assets) · [分场景图表](chat_yearbook/plates.py) · [图册](chat_yearbook/album.py) |
| 验证或打包 | [贡献指南](CONTRIBUTING.md) · [Skill 打包脚本](scripts/build_skill.py) |
