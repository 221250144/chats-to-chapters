# 围桌小记

先读群里发生的事，再沿着同一件事找不同人。整理一张私有表，逐人记录提议、接话、行动、事后跟进、反例和消息位置。用 `leads.json` 的 `speakers` 与 `directions` 选入口。`duets` 列出发言量前 16 位以内的组合。`together` 是共同出现的片段数，`a_quotes_b` 与 `b_quotes_a` 分别是两个方向的引用次数。`entry` 和 `first_by_year` 给出同段发言的切入位置。其他成员仍有个人入口和引用记录。把偶尔发言的人列入回读，不按消息量替成员分配性格。

## 逐人

```sh
python3 "$TOOL" read "$SOURCE" --config "$BOOK" --person P3 --limit 4 --show-text
```

对话短时读完。长记录要找同一个人在不同日子、不同事情中的表现。写 `profile` 时称呼明确，至少写出一件能复核的行为。一次主动排班只说明当时接了排班。只有多次表现和例外都读过，才说“在这几次活动里常常……”。材料太薄就保留具体瞬间或略过。避免心理诊断和现实身份猜测。

## 逐对

```sh
python3 "$TOOL" scenes "$SOURCE" --config "$BOOK" --pair P2 P3 --quoted --one-per-year --limit 30 --show-text
python3 "$TOOL" scenes "$SOURCE" --config "$BOOK" --pair P2 P3 --limit 5 --show-text
```

- 第一条找两人之间任一方向的明确引用。`links` 每对先给引用者消息位置，再给原句位置，可能跨段。只检查目标成员间的那条边，远处的原句用 `--at` 另读。第二条只要求两人同段发言。没有引用标记也能写共同处理过的事，只要上下文明确，别把同场说成直接回复。
- 在 `pair` 中把目标两人列入 `people`，证据保留双方消息。写明确引用时同时保留原句和引用它的句子。`pairs_without_replies` 列出书稿证据中没有直接引用的组合。`one_way_replies` 按引用者、被引者列出只有一个方向的组合。`pairs_with_mutual_replies` 是各自的配对篇合计能核对两个方向的组合数。即使同一对朋友写了多篇，也只计一次。
- 小群逐一检查所有组合，用 `unwritten_pairs` 对照遗漏的人物关系，每对都先找材料。大群优先点名成员、反复协作和分工发生变化的搭档，也看看连接不同话题的人。若用户要求全员，检查 `unprofiled`，交代未能成篇的原因，不能为了凑齐组合编故事。

## 编排

用 `year` 或 `story` 串起共同经历。再用 `change` 找到分工变化，配人物小传和双人故事。对有明显分工变化的组合，用 `beats` 找到两三个不同时候的共同场景。每篇都要带来新细节，别把同一段话写三遍。[虚构书稿《旧书摊的三个春天》](../chat_yearbook/samples/group.book.json) 中，交接表的一列是怎样补上的，比笼统地说“两个人配合默契”更能交代他们怎么相处。
