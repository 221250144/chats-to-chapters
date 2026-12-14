# 从一次对话写到几年以后

## 取材顺序

先看 `leads.json`。`timeline` 列出每个有记录年份的开头、结尾、长度居中的一段、最长的一段和跨人引用最多的一段。`speakers` 给每个人一个入口。`directions` 里 `example` 按“引用者消息、原句”排列。`clusters` 按相似内容找各年的代表段落，没有合格材料时为空。分组编号没有主题含义，看过材料再命名。

再看 `trails`。`repeated_lines` 给出跨日重复短句的第一条、换人第一次说的位置和最后一条，`returns` 给出空白期两端，`later_replies` 是跨日期的明确引用。只取候选，不保存原句。用 `read --positions` 一次读两端，必要时向前或向后多读一段。`speakers` 中的 `year_bounds` 是成员每年出现的首尾片段边界。

`callbacks` 用较少重复的用语，把间隔至少 30 天的两段话配在一起。用 `before`、`after` 一次定位两段。先读两三对，看看一件小物、一个称呼或一句约定，换了场景还有没有后续。两段文字接近也可能只是巧合，先检查人、事、时间能否接上。两种说法完全不同的后续要另找。

1. 尽量通读短对话。长记录先看各年寻常日子和转折，再去看数量最高的片段。若用户要求完整通读，用 `read` 按顺序分批走完并记录进度。不要用搜索结果替代通读。
2. 在私有工作区维护取材笔记，记下主题、日期、发言人、位置、接话、后续和可能相反的例子。一个片段用一次编号即可。优先补上还没读到的年份和人物。
3. 遇到重复出现的物件、约定、称呼或分工，找它较早和较晚的用法。换一种说法再找一次。检索召回的相似片段也可能在说两件事。
4. 检查一处能推翻初稿的反例。比如后来都改约午后，年底还提到早起，就写“多了一种选法”，不要断言“再也不早起”。

## 回读命令

以下例子沿用 SKILL.md 设置的变量。只有获准回读时才带 `--show-text`。去掉它可先看编号。把例子里的位置和成员换成本次实际值。

```sh
python3 "$TOOL" read "$SOURCE" --config "$BOOK" --limit 6 --show-text
python3 "$TOOL" read "$SOURCE" --config "$BOOK" --person P2 --limit 3 --show-text
python3 "$TOOL" read "$SOURCE" --config "$BOOK" --positions 8 22 38 --show-text
python3 "$TOOL" scenes "$SOURCE" --config "$BOOK" --at 22 --show-text
python3 "$TOOL" scenes "$SOURCE" --config "$BOOK" --query 相机 --one-per-year --limit 30 --show-text
python3 "$TOOL" scenes "$SOURCE" --config "$BOOK" --similar 22 --limit 5 --show-text
```

`--positions` 一次接受 1 到 30 个消息位置，返回去重后的完整片段，按时间排序。它不能和人名或翻页游标合用，不代表已通读。顺序阅读的下一批给 `read` 加 `--after N`，N 取上一批返回的 `next_after`，为空即读完所选范围。按人过滤仍保留同段其他人的发言。没有过滤器时可把所有批次的消息数与 `leads.summary.messages` 对齐。片段按跨日、停顿至少半小时、最多 24 条切分。引用可能指向前一段，用 `--at` 另找原句。`--one-per-year` 仍受 `--limit` 限制。若已有获准在本地使用的兼容 ONNX 权重，可给 `prepare`、`--query` 或 `--similar` 加 `--model-dir`。[检索细节](../docs/reading.md)

## 长记录要追到哪里

面对几十万条记录，先把 `leads.json` 当索引读。按需提取一个年份或一个人的条目，不把整份索引塞进对话。年度概览和聚类样本里很容易漏掉平常日子。按人物、时间和同一件事分别走一遍，再回读相邻材料。

```sh
PROGRESS="$WORK/progress.json"
python3 "$TOOL" read "$SOURCE" --config "$BOOK" --progress "$PROGRESS" --highlights 2024 --spread --limit 12 --show-text
python3 "$TOOL" read "$SOURCE" --config "$BOOK" --progress "$PROGRESS" --track 1 --person P2 --limit 4 --show-text
python3 "$TOOL" read "$SOURCE" --config "$BOOK" --progress "$PROGRESS" --positions 22 38 --context --show-text
python3 "$TOOL" scenes "$SOURCE" --config "$BOOK" --progress "$PROGRESS" --similar 22 --unseen --limit 3 --show-text
python3 "$TOOL" progress "$SOURCE" --config "$BOOK" --progress "$PROGRESS"
```

- **跨月抽样。** `--spread` 从有候选的月份中均匀取样，每月最多一段。`--limit 12` 可以覆盖这一年所有有候选的月份，`--limit 4` 在全年有候选时选一、五、八、十二月。看 `selection.returned_months` 核对返回结果。抽样单次结束，不能加 `--after`。去掉 `--spread` 才会按时间分页，第一页有可能只读到一月。
- **按月补读。** `months` 每月最多给六个片段，尽量分散在不同日子。留意跨日引用 `revisit`、来回发言 `turns`、多次引用 `most_links`、多人同场 `together`、常见长度 `typical` 和短对话 `quiet`。`earlier` 是片段所引的最早位置。`--highlights` 只返回该年入选的片段，单人独白可能缺席。另沿 `speakers` 补回没有被挑中的人。没有候选的月份仍可按顺序回读。
- **按说法追踪。** 在书稿中写好 `terms` 后，`--track 1` 跟踪第一个词，`matches` 给出命中位置，使用和出图相同的匹配规则。叠加 `--person P2` 要求命中者是 P2，保留该段其他人的上下文。沿线索找词出现之前、换了说法之后的聊天，`scenes --similar` 可补相关场景。
- **按前后文核对。** `--positions` 额外给出 `intervals`，按去重后的时间顺序列出指定位置之间相隔的秒数和日期差。两句间若有其他消息，不能直接写成回复速度。加 `--context` 时最多给十个位置，自动带上前后各一个片段。有时相邻片段相隔几个月，核对实际日期再写。授权读取整段上下文时才用。
- 上述三种模式互斥。前两种不加 `--spread` 时可用 `--after` 分页。读完候选只说明选读完成。若要逐条通读，另用不带过滤的 `read` 从头读到末尾。

## 核对实际选读范围

查不同主题时沿用同一份 `--progress` 文件。只有带 `--show-text` 的 `read` 和 `scenes` 成功输出后才登记整段，按片段去重。默认会重读，`--unseen` 只取未登记的段。检索命中用 `--unseen` 节省重复阅读，校读、检查上下文和恢复被截断的输出时去掉它。多次翻页应串行执行。进度绑定同一份输入和日期范围，换主题、改标题、调整篇章都能沿用。新会话或新范围另选文件。

`progress` 的 `shown_messages`、`shown_passages`、`shown_days`、`shown_months` 统计已经送到终端的内容。`years` 按年列出输出数和总量。`unseen_evidence_count` 统计书稿证据里未登记的消息数。用 `unseen_evidence` 中列出的前 30 个编号配合 `read --positions` 补读，再查一次。进度文件只帮助查漏，输出可能被截断或没看完。实际读了多少，要结合回读笔记说明。只做过检索、统计或校验不能说通读。

## 写进书稿

直接编辑 `prepare` 创建的 `book.json`，不要照抄另一份文件的指纹或行号。`title` 建议 4 至 12 字，`subtitle` 放一个能在文中找到的细节。`aliases` 让每个编号对应不同称呼，`terms` 可留空，图中只展示前六个。词默认按包含统计。只在单独出现时有意义的短句、暗号或标点也放进 `exact_terms`，例如 `"terms":["出发","!"],"exact_terms":["!"]`。不准摘录时，不把原句拿来当标题、图注或暗号。写作过程中用来找材料的临时选词，在交付前从 `terms` 以及相关匹配设置里删除。用读者认得的具体事物命名篇章，避免模板评语、角色标签、情绪打分和一律上扬的结尾。

以 `verify` 返回的 `term_audit` 逐项检查，`index` 对应 `terms` 中从 1 开始的序号。`whole` 是单独成条，`inside` 是嵌在别的文字里，`skipped` 是因匹配规则被跳过的条数。`only_within` 给出只因另一个更长选词而命中的数量，以该长词的序号为键。各项可能重叠，不能相加。用 `check_positions` 回读几个命中样本，特别留意单字、同音和否定句。

例如想找修车时的“车”，却命中了“火车”。可把 `"term_exclusions":{"车":["火车"]}` 写入书稿。这样“火车来了”不算，“下火车去修车”仍记一条。排除词不自动显示在成品中。词语含义模糊就改用更具体的词或删掉。不让读者看到的短语不要放进 `terms`。

下面是一篇独立的 `readings` 元素，仅与虚构的 [堤岸对话](../chat_yearbook/samples/duo.jsonl) 对应。

```json
{
  "kind": "change",
  "people": ["P1", "P2"],
  "title": "出发前多了一句提醒",
  "body": "两次没能拍照，留给第三次出门一个小提醒。",
  "beats": [
    {"at": 8, "body": "头一年，风筝想把相机留在家里，好好看一眼。"},
    {"at": 22, "body": "隔年带上了，爬到半山才发现没电。"},
    {"at": 38, "body": "第三年元旦，风筝又提带相机，小雨先想起了充电。"}
  ],
  "plate": {"page": 9, "caption": "相机，一回没带，一回没电。元旦出门前，小雨先把上次的教训翻了出来。"},
  "lines": [8, 9, 10, 22, 23, 38, 39],
  "quotes": [22, 38, 39]
}
```

- `lines` 从 1 开始，使用排序去重后的 `pos`。每篇 1 至 48 条，递增、无重复。按需要选取各阶段证据。`quotes` 为其中可展示的递增子集。只要有一句不宜展示，就不要选它。别在 `body` 手抄原文来绕开显示开关。
- `beats` 是可选的 1 到 8 个场景。`at` 必须来自本篇 `lines` 且逐项递增，日期由脚本取出。每段 `body` 至多 400 字。原句会接在所属场景之后，直到下一个 `at`。篇首 `body` 写出这一篇值得回读的原因，把具体经过留在场景里。短篇不用拆段。
- `plate` 可选。先运行 `verify` 看本次 `chart_plan`，按主题选页，再参照[图册指南](visualization.md)填写短文。
- `people` 填该篇着重写的人，须在证据中发过言。可留空，筛选会用全部证据的作者。`profile` 指定一位，`pair` 指定两位。`year` 只写同一年，`change` 至少跨两天，`moment` 留给一个瞬间，`story` 用于其余叙事。
- 每篇先写一个场景，再让动作或下一句话推进。叙述中使用清晰的称呼。摘录保持原样。没有依据的性别代词换成已经核实的称呼。若材料中数量有变化，分别核对计划、损耗、实际收到的数量。时间、消息量、引用次数都查脚本，计划与发生、相邻与回复、暂时缺记录与关系变化分开写。
- 用户要做公开版本时，删除涉及地址、账号、家庭、健康、第三人或可识别事件的细节，必要时整篇省去。化名、正文、主题词、精确日期和频率都可能识别个人。公开之前单独核对范围和授权。

## 复核

`verify --show-text` 会一次输出本书所有篇章、证据和展示标记。仅在已授权且篇幅允许时用。长书逐篇按 `lines` 用 `scenes --at` 校读。核对原句前后、谁先提出、谁实际做了、是否存在否定或玩笑。删除没有依据的动作和因果。章节少时宁可交一册短书。多年的材料要看 `year_pieces` 和 `cross_year_pieces`。检查 `months_without_evidence` 中的空白区间，有必要再补读。没有必要为每个月凑一段。年份碰巧在一篇中提到，不等于认真写过那一年。`single_day_portraits` 标记主角仅一天有证据的小传，`unwritten_pairs` 列出已写小传但尚未合写的组合。检查是否还有材料，缺少依据就不写。记录覆盖和局限放进交付说明，书页只留故事。
