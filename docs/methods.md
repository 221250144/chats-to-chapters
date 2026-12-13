# 统计口径与数据结构

[导入约定](formats.md) · [人工解读与片段检索](reading.md) · [实现](../chat_yearbook/analysis.py)

## 从文件到一条观测

`normalize` 只保留直接发出的非空文字。带同一消息 ID 的规范记录完全相同就去重，字段有冲突就报错。缺少 ID 时即使内容与时间都相同也保留。按时间稳定排序，同一时刻沿用原文件的顺序。

按最早一次有效发言分配 `P1`、`P2` 等代号，从 1 起给每条文字分配 `pos`。`pos` 指排序去重后的序号，与平台消息 ID 和原文件行号分开。日期筛选发生在编号之后，包含起止两天。`P1` 只说明谁先发言，无法由此确定谁是导出者。

程序检查引用 ID 是否已经出现，能核对来源账号时再比对账号。引用发生在原句之前、目标不是有效文字、作者不符等情况记为 `unmatched`。没有目标 ID 的引文卡片无法构成引用边。未导出的语音、图片与撤回内容都可能改变人眼看到的顺序。

`inspect` 的 `skipped`、`duplicates` 和 `unmatched` 针对整份输入。ChatLab 的文件头和成员行不计入跳过数。`inspect.people` 给出首条有效发言位置及总条数。

## metrics.json · schema 1

`analyze(tx)` 返回同一结构，键中的人名固定使用 P 编号。只有 `terms` 和各时间桶中的词是显式传入的文字。输入摘要、原话、配置别名与人工解读均不在该文件中。

| 路径 | 说明 |
| --- | --- |
| `kind`、`period` | `duo` 或 `group`。首尾消息的带时区 ISO 时间。 |
| `summary` | `messages` 文字条数，`speakers` 有发言人数，`days` 有记录天数，`shared_days` 至少两人发言的天数，`longest_streak` 连续有记录的最长自然日数，`sessions` 会话段数。 |
| `summary.quotes` | 目标和引用均在所选范围且来自不同发言人的引用条数。同一人自引计入 `self_quotes`，目标在筛选范围之前的计入 `outside_quotes`，互不重叠。 |
| `people.P1` | `messages`、去空白后的 `characters`、`days`、首句和末句天数 `first` / `last`、开场次数 `starts`、`quotes_sent`、`quotes_received`、`switches`、`median_gap_seconds`、`echoes`。 |
| `days` | 按日期给出条数、每人发言量 `by`、`first` 和 `last` 发言人。当天仅一条时首尾同属一人。 |
| `months`、`years` | 每个有记录的月份或年份含 `messages`、`by`、`quotes` 和 `terms`。引用归入引用者发言所在时期。缺少的日期或词条表示没有相应记录，不代表人没有见面。 |
| `hours`、`weekdays` | 分别是从 0 时开始的 24 个计数，从周一开始的 7 个计数。 |
| `edges` | 每行有 `from`、`to`、`quotes`、`years`，方向为引用者到原作者。只输出有证据的有向边。 |
| `terms` | 配置中词语的顺序。只在当条正文内匹配，按 Unicode casefold 忽略大小写，命中一次或多次都记一条。可有多个词命中同一条。 |

当消息跨自然日，或者距上一条至少 30 分钟，划为新段。第一条总是新段开场。段内发言人改变一次，后发者的 `switches` 就增加一次。`median_gap_seconds` 是这些相邻文字的时间间隔中位数。没有观测时为 `null`，同一时刻允许为 0。群里相邻两人可能各自谈论不同事情。`echoes` 只在上述换人时比较两句，去首尾空白并忽略大小写。

可用下式检查输出的一致性。

```text
sum(people[*].messages) = sum(hours) = sum(weekdays) = summary.messages
sum(people[*].first) = sum(people[*].last) = summary.days
sum(people[*].quotes_sent) = sum(people[*].quotes_received) = sum(edges[*].quotes)
```

## 输出文件

| 文件 | 内容 |
| --- | --- |
| `daily.csv` | 活跃日期、文字条数、发言人数、首尾发言人代号。 |
| `people.csv` | 一人一行，指标同 `people`。 |
| `edges.csv` | 单向引用计数，按次数降序。要逐年分析时读 `metrics.json` 的 `edges[].years`。 |
| `figures/*.svg` | 日历、年度发言份额、小时、星期、首尾、开场、换人间隔、引用矩阵、选词变化。未选词时末图统计相同接话。 |
| `report.md` | 指向同目录下 `figures/` 的相对链接。 |
| `report.html` | 同一份结果，包含内联 SVG 和样式，无脚本或外部资源。 |

日历按 `log(1 + 当日条数)` 相对最高值分级，范围内无文字的日子为灰色。年度图取发言最多的五个人，其余合并。首尾、开场、换人间隔和相同接话图取前十人。引用矩阵显示前八人，颜色按展示范围内计数的平方根分级。榜单相同时先出现的人排在前面。报告表格取前二十人，完整数据在 CSV 和 JSON 里。选词图取前六个词，数值为该年命中条数除以全年文字条数再乘 1000。

## 边界

- 基础统计在内存里完成。JSONL 逐行解析，完整记录仍需排序，主要开销随记录数增加。整份 JSON、检索和报告渲染会占用额外内存。
- 两个人在群里的发言份额与引用次数可用来选取回读片段。关系好坏、真实情绪、通话时长和未留记录的线下事件都不能从这些数值推断。
- 词语是分析者主动指定的。没有预设情感得分。需要找同义表达时可试用[本地向量检索](reading.md#可选的本地向量检索)，再核对原句。
