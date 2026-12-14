# 如何把一种聊天格式接进来

聊天还在手机或电脑上时，先看 [QQ 与微信导出指南](export.md)。一次只读一个会话。文本使用 UTF-8，允许 BOM。按扩展名推断容器，也可用 `--format jsonl|csv|json|qce|chatlab|wechat|wechat-group` 指定。仓库不包含登录、读取客户端数据库或提取密钥的代码。

## 三条消息就可以开始

把下面内容保存在仓库外的 `../private/chat.jsonl`，一行一条 JSON。

```jsonl
{"id":"a","time":"2025-01-01T08:00:00+08:00","sender":"sun","text":"去码头吗"}
{"id":"b","time":"2025-01-01T08:00:42+08:00","sender":"moon","text":"带杯热的","replyTo":"a"}
{"id":"c","time":"2025-01-02 10:20","sender":"sun","text":"出发了"}
```

```sh
python3 scripts/chapters.py inspect ../private/chat.jsonl
python3 scripts/chapters.py build ../private/chat.jsonl -o ../private/first
```

打开 `../private/first/index.html`，可以看到 3 条文字、2 天、1 次跨人引用。`P2` 引用了 `P1`。也可以把相同对象写成 JSON 数组，或改用 CSV。

```csv
id,time,sender,text,replyTo
a,2025-01-01T08:00:00+08:00,sun,去码头吗,
b,2025-01-01T08:00:42+08:00,moon,带杯热的,a
c,2025-01-02 10:20,sun,出发了,
```

| 通用字段 | 约定 |
| --- | --- |
| `time` 或 `timestamp` | ISO 日期时间，至少精确到分钟。也接受 Unix 整数秒、毫秒或对应的十进制字符串。以 `100000000000` 为毫秒分界，早于 1973 年的毫秒时间请改写成 ISO。请勿同时提供两个时间字段。 |
| `sender` | 会话内稳定的字符串或整数。昵称会变化也能重名，优先使用稳定的平台标识。 |
| `text` | 本人新写的文字。空白跳过。平台拼接了引文时，请先拆开。 |
| `id` | 可选。消息级唯一标识。存在时用它去重。 |
| `replyTo` | 可选。被引用消息的 `id`。转发预览、相邻发言和 @ 不算引用。 |
| `conversation` | 可选。多行若提供，必须始终一致。缺省时脚本无法判定多个来源是否误拼在一起。 |
| `conversation_type` | 可选。`private` / `group` 或 `1` / `2`。缺省时按发言人数推断，超过两人记为群聊。 |
| `system`、`recalled` | 可选。为真时跳过整条记录。通用格式只读文字类型，请先去除媒体行。 |

时间默认转入 UTC+08:00，缺省时区的 ISO 输入按 UTC+08:00 解释。读取器接受年份 1970 至 2099。需要换统计时区时，可在 Python 中用 `load(path, zone=timezone.utc)`。无时区输入的解释不随宿主系统变化。

## 平台格式

| 类型 | 读取范围与限制 |
| --- | --- |
| [QQ Chat Exporter 普通 JSON](https://github.com/shuakami/qq-chat-exporter/blob/v6.3.2/qq-chat-export-core/src/types.rs) | 根对象含 `chatInfo` 和 `messages`。时间戳用毫秒。`content.elements` 中只拼接 `text` 与具名 `at`。`reply` 提供目标 ID，若带 `senderUin` 还需核对作者。系统消息、撤回、图片和嵌套转发不计。暂不处理压缩包、简化 JSON 和 HTML。 |
| QQ 文字 JSONL | 见下文 `qq-text-v2`。扩展名 `.jsonl` 或 `.ndjson`，读取 `text` 与独立的引用标识。 |
| [QQ 批量整理](export.md#多个会话只保留文字) | `extract-qq` 接受一份或多份 QCE 普通 JSON，按文件输出上述通用 JSONL 格式。`id` 与 `replyTo` 使用文件内序号，`sender` 使用发言代号。`summary.json` 仅用来核对，不作为会话输入。 |
| [微信合并转发](export.md#导出微信) | `.txt` 或 `.zip`。ZIP 内须有且仅有一份名为 `聊天记录.txt` 的未加密文本，支持存储或 Deflate，文本上限 64 MiB。每条以 `·昵称` 和 `2025年5月6日 09:10` 两行开头，随后可以有多行正文。昵称用作发言标识。常见的独立附件占位行会被略过。文本本身以中点开头或含引用预览时请人工检查。群聊可显式指定 `--format wechat-group`。 |
| [ChatLab 0.0.2](https://docs.chatlab.fun/standard/chatlab-format) | 根对象含 `chatlab.version`、`meta.type`、`messages`，或首行是 `_type=header` 的 JSONL。跳过成员信息，仅统计数字 `type=0` 的 `content`，时间戳用秒。支持额外存在的 `platformMessageId` 和 `replyToMessageId` 作为引用线索。没有这两个扩展字段时不会恢复引用。 |

QQ 文字 JSONL 的最小结构如下。此格式是对 QQ 文字导出的约定，和上面 QCE 原始 JSON 分开处理。

```jsonl
{"export_schema":"qq-text-v2","platform":"qq","conversation_id":"room","conversation_type":2,"message_id":"a","timestamp":"2025-01-01T08:00:00+08:00","sender":{"uid":"sun","uin":"a1"},"text":"去码头吗"}
{"export_schema":"qq-text-v2","platform":"qq","conversation_id":"room","conversation_type":2,"message_id":"b","timestamp":"2025-01-01T08:00:42+08:00","sender":{"uid":"moon","uin":"b2"},"text":"带杯热的","quoted_text":[{"messageId":"a","senderUin":"a1"}]}
```

QQ 发送者优先用 `uid`，缺失时用有效的 `uin`。同一个人在不同记录中交替使用两套标识时，请在导入前统一。`quoted_text` 最多允许一条，`forwarded_text` 不进入正文。程序没有从显示名反推账号的步骤。

## 加一个读取器

[examples/extension.py](../examples/extension.py) 用十几行代码把竖线分隔的日志转成 `Record`。运行 `python3 -m examples.extension` 可同时试用读取器和自定义指标。

1. 按来源解析时间，创建带时区的 `Record(at, sender, text, key, reply)`。可选的 `room`、`kind` 供核心检查会话一致性。跳过系统行可产出 `None`。
2. 用 `normalize(iterator)` 取得 `Transcript`。每份记录保留独立的发送者编号和消息位置。
3. 调用 `analyze(tx)` 只取数据，或 `export(tx, output)` 同时输出图和报告。

请用少量虚构数据覆盖异常分支，特别是冲突 ID、混入另一会话、媒体卡片和没有原消息的引用。要把新格式并入 CLI 时，再扩展 [adapters.py](../chat_yearbook/adapters.py) 中的 `FORMATS`、`_read` 和相应的测试。
