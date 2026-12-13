# chat-yearbook · 聊天记录分析与年鉴复现

用 Python 分析已经导出的私聊和群聊。给定一个会话，计算聊天节奏和引用关系，按年份找回相关段落，再把有原文依据的解读整理成一份静态年鉴。

**两个人互相引用的次数完全一样，他们的互动方式也一样吗？** 仓库里用两组虚构对话，把从读入一条消息到复核一句解读的过程完整跑了一遍。

## 一条命令复现

在仓库根目录运行，Python 3.9 及以上，基础流程仅使用标准库。

```sh
python3 -m chat_yearbook demo
```

| 示例 | 直接文字 | 跨人引用 | 读取原始数据和带引文的解读 | 生成结果 |
| --- | ---: | ---: | --- | --- |
| 小雨和风筝去堤岸 | 53 | 14 | [对话](chat_yearbook/samples/duo.jsonl) · [解读](chat_yearbook/samples/duo.json) | `out/demo/duo/` |
| 四个人一起摆旧书摊 | 60 | 31 | [对话](chat_yearbook/samples/group.jsonl) · [解读](chat_yearbook/samples/group.json) | `out/demo/group/` |

每份结果有独立的 `report.html`、`report.md`、`metrics.json`、三张 CSV 表和九张 SVG 图。可以直接打开 HTML，或从 JSON 继续分析。无需账号、服务器或模型。

## 一次能复核的分析

![旧书摊群聊的引用矩阵，行是引用者，列是原作者](docs/figures/group.svg)

海盐和潮汐各引用了对方 5 次。按年拆开，方向发生了变化。

```sh
python3 -m examples.extension
```

| 引用者 → 原作者 | 2023 | 2024 | 2025 |
| --- | ---: | ---: | ---: |
| 海盐 → 潮汐 | 0 | 2 | 3 |
| 潮汐 → 海盐 | 3 | 1 | 1 |

想知道这些变化对应什么事，可以先按成员筛出互相引用的片段，再读两年的上下文。

```sh
python3 -m chat_yearbook scenes chat_yearbook/samples/group.jsonl --pair P2 P3 --quoted --one-per-year
python3 -m chat_yearbook scenes chat_yearbook/samples/group.jsonl --at 34 --show-text
python3 -m chat_yearbook scenes chat_yearbook/samples/group.jsonl --at 45 --show-text
```

> 2024 · 潮汐　有退书的位置吗<br>
> 2024 · 海盐　漏了，加一列
>
> 2025 · 海盐　交接表也得改，不能只记卖出去的<br>
> 2025 · 潮汐　我画了个交换栏，等会发过来

这两次改表，一次是潮汐挑出遗漏，海盐动手补上，另一次则是海盐提醒，潮汐已经画好了新栏。数字给出了值得回看的方向，具体分工要回到对话里核对。把这个观察写进 [group.json](chat_yearbook/samples/group.json) 时只记录解读和消息编号，导出时再从同一份输入取原话。

另一个例子里，小雨在 15 个有聊天记录的日子里开了 8 次头，风筝有 9 次说了当天最后一句。用 `--query 相机 --one-per-year` 可以找回同一个话题跨年的变化。

![双人示例的首句和末句，按有记录的自然日统计](docs/figures/duo.svg)

## 不知道从哪里读起

在仓库根目录运行 `python3 -m examples.discover`，无需先猜关键词。脚本按语言相似度给虚构群聊分组，并返回每组各年份的代表片段编号。例如，最大一组会选出 2023 年还剩几本书、2024 年怎么交接、2025 年少记一本的三段。用 `scenes --at` 查看上下文，再决定如何概括这组话题。[聚类示例与限制](docs/reading.md#先探索再提问)

## 换成自己的数据

只读已经导出的单会话文字。支持通用 JSON 数组、JSONL、CSV、QQ Chat Exporter 普通 JSON、QQ 文字 JSONL 和 ChatLab 0.0.2 文字子集。[字段与格式限制](docs/formats.md)

把原始文件和私人结果放在仓库之外。下面假定文件叫 `../private/chat.jsonl`。

```sh
python3 -m chat_yearbook inspect ../private/chat.jsonl
python3 -m chat_yearbook analyze ../private/chat.jsonl -o ../private/stats
```

默认使用 `P1`、`P2` 等编号，不导出原话。需要写解读时，先生成一份本地 JSON 草稿。编辑方式和检索命令见[分析手册](docs/reading.md)。

```sh
python3 -m chat_yearbook init ../private/chat.jsonl -o ../private/notes.json
python3 -m chat_yearbook scenes ../private/chat.jsonl --query "出发" --one-per-year
python3 -m chat_yearbook analyze ../private/chat.jsonl --config ../private/notes.json -o ../private/annotated
```

- 加 `--since 2024-01-01 --until 2024-12-31` 可以限定时期。默认读完整输入。
- 在终端查看命中段落用 `--show-text`。把选定的原句写进 HTML 和 Markdown 需额外指定 `--include-quotes`。演示数据已开启摘录。
- 添加过消息或换过数据，旧草稿会被拒绝。输出目录若有不同结果，也会停止，避免覆盖。
- 代号、时间、关系图和人工解读仍可能暴露身份。分享前请征得参与者同意，并逐项检查。[隐私与报告问题](SECURITY.md)

## 在自己的代码里使用

```python
from chat_yearbook import analyze, find_scenes, load

tx = load("chat_yearbook/samples/group.jsonl")
metrics = analyze(tx, terms=["交接表", "换书"])
print(metrics["summary"]["quotes"])  # 31

for scene in find_scenes(tx, pair=("P2", "P3"), quoted=True, one_per_year=True):
    print(scene.as_dict())  # 仅日期、编号、发言人和引用边
```

| 想改哪里 | 从这里读 |
| --- | --- |
| 适配新的导出格式 | [Record 与 normalize](chat_yearbook/model.py) · [内置读取器](chat_yearbook/adapters.py) |
| 写一个新统计量 | [统计函数](chat_yearbook/analysis.py) · [自定义读取器和按年比较](examples/extension.py) |
| 寻找跨年片段 | [词项检索](chat_yearbook/scenes.py) · [可选本地 ONNX 检索](chat_yearbook/semantic.py) |
| 编排解读和引文 | [配置校验](chat_yearbook/notes.py) · [双人和群聊分析手册](docs/reading.md) |
| 换图或调整输出 | [九张 SVG](chat_yearbook/figures.py) · [报告和表格](chat_yearbook/report.py) · [指标字典](docs/methods.md) |

需要从仓库外调用时，可在虚拟环境里运行 `python3 -m pip install -e .`，之后使用 `chat-yearbook --help`。可选的向量检索需要自行准备本地模型。[使用条件与示例](docs/reading.md#可选的本地向量检索)

## 验证与贡献

```sh
python3 -m unittest discover -s tests -v
python3 -m scripts.reproduce
```

第二条命令在临时目录重建两份报告，检查上方的统计结论，并逐字节比较 README 引用的两幅图。新增格式、指标和反例都欢迎通过 PR 贡献，请只提交虚构数据。[贡献指南](CONTRIBUTING.md) · [MIT 许可证](LICENSE)
