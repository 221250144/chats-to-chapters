# 怎样导出 QQ 和微信聊天记录

第一次做，先拿一个会话里双方都说过话的一小段试跑。能看到预期的日期、人数和文字条数，再扩大范围。只处理自己有权使用的记录，原件和输出都留在仓库外的私人目录。

| 现在的情况 | 从这里开始 | 最后交给脚本的文件 |
| --- | --- | --- |
| 手机上有旧消息，电脑上看不到 | [把手机记录带到电脑](#把手机记录带到电脑) | 先在电脑客户端核对旧消息，再往下走 |
| 电脑 QQ 有记录 | [导出 QQ](#导出-qq) | QQ Chat Exporter 普通单文件 JSON |
| Mac 微信能合并转发到其他应用 | [导出微信](#导出微信) | 原始 ZIP 或其中的 `聊天记录.txt`，二选一 |
| 已有 CSV、JSON、JSONL 或 ChatLab 文件 | [检查文件](#检查文件) · [输入格式](formats.md) | 每份只含一个会话 |
| 想先试一遍，暂时不使用真聊天 | [两份虚构样例](#两份虚构样例) | 按下方示例保存即可 |

已经安装 Skill 的话，可以先这样问。

> $chats-to-chapters 聊天还在安卓手机上，电脑是 Mac。我只想做一个 QQ 群的纪念册。先带我把这一群导出成能用的文件，检查范围就好，不要把原文发到对话里。

**手动运行**　需要 Python 3.9 或更高版本，基础流程无需安装 Python 依赖。先按 [README 安装](../README.md#装进-codex)。如果使用默认安装位置，在终端执行 `cd "$HOME/.agents/skills/chats-to-chapters"`。其他位置请进入包含 `scripts/chapters.py` 的项目根目录。Windows 可将 `python3` 换成 `py -3`。下文 `../private/` 代表你自己的私人文件夹，建议替换为仓库和 Skill 安装目录之外的绝对路径，保留引号。

## 把手机记录带到电脑

手机和电脑登录同一账号，按客户端提示连到同一 Wi-Fi。入口因版本和系统不同可能略有差异。

- **手机 QQ** 打开「头像 → 设置 → 通用 → 聊天记录管理 → 备份/迁移聊天记录到电脑」。若提供迁移到电脑并在电脑查看的选项，选中目标会话并在电脑端确认。只有备份选项时，备份可以留作恢复用，脚本不能分析备份目录。[QQ 迁移与备份说明](https://consumer.huawei.com/cn/support/content/zh-cn01118495/)
- **手机微信** 打开「我 → 设置 → 聊天记录管理 → 导入与导出 → 导出到电脑」。部分版本在「通用」下。可选「仅导出指定聊天记录」，在电脑微信确认接收。这里的“导出到电脑”让电脑微信可以查阅，接下来还要把选中的聊天保存为文件。[微信迁移、备份和导出说明](https://consumer.huawei.com/cn/support/content/zh-cn16125187/)

**如何核实进度**　在手机找出一条较早的文字、一条中间年份的文字和最近的一条文字，然后在电脑对应会话中查找。若电脑或导出器里看不到旧消息，先保留手机原件，重新核对账号、所选会话和迁移范围。即使备份完成，也不能据此确认全文已转移。抽查通过仍可能有缺段。

## 导出 QQ

下面以第三方工具 [QQ Chat Exporter v6.3.2（QCE）](https://github.com/shuakami/qq-chat-exporter/releases/tag/v6.3.2) 为例。已有普通 JSON 可直接跳到[检查文件](#检查文件)。QCE 完整模式需登录 QQ，请先了解第三方客户端的权限和账号风险，自行决定是否使用。聊以成书不附带 QCE，也不代为登录。

1. **选安装包。** 电脑先装好 [QQ](https://im.qq.com/)。按 [QCE 使用指南](https://github.com/shuakami/qq-chat-exporter/blob/v6.3.2/docs/guide.md) 选对应系统的完整模式。独立浏览模式只能查看已经导出的本地文件。

   | 电脑 | 在该版本的 Releases 里选什么 | 如何启动 |
   | --- | --- | --- |
   | Windows x64 | `QQChatExporter-Installer-*.exe` 或 `NapCat-QCE-Windows-x64-*.zip` | 运行安装程序，或解压后双击 `launcher-user.bat` |
   | Apple 芯片 Mac | `NapCat-QCE-macOS-arm64-*.tar.gz`，预览支持 | 先看 [macOS 准备步骤](https://github.com/shuakami/qq-chat-exporter/blob/v6.3.2/docs/macos-deploy.md)，准备好命令行工具，退出日常 QQ，在解压目录运行 `./launcher-user.sh` |
   | Linux x64 | `NapCat-QCE-Linux-x64-*.tar.gz` | 按 [Linux 部署说明](https://github.com/shuakami/qq-chat-exporter/blob/v6.3.2/docs/linux-deploy.md) 准备环境，在解压目录运行 `./launcher-user.sh` |

   Mac 上请用 ⌘Q 完全退出 QQ，导出过程中保持日常 QQ 关闭。根据 [QCE 的 Mac 说明](https://github.com/shuakami/qq-chat-exporter/blob/v6.3.2/docs/macos-deploy.md)，首次启动会准备一份专用 QQ 副本并共用本机聊天数据。Intel Mac 无法使用这份 arm64 包，可在支持的设备上取得 JSON 后再带回 Mac 分析。

2. **选会话。** 本人按启动器提示完成登录，在本机打开它显示的 QCE 页面，找到好友或群聊，核对名称和一段旧消息，选择「导出」。不要把登录二维码、访问令牌或控制台截图发给智能体。导出页面只在本机使用。
3. **选范围和格式。** 跨年回顾选「全部消息」，单年回顾选对应日期。格式选 **JSON**，关闭「流式导出（超大消息量专用）」，开启「快速导出（跳过资源下载）」，可关闭系统消息和头像。快速导出仍然可能保留非文字消息的结构。[QCE 导出选项](https://github.com/shuakami/qq-chat-exporter/blob/v6.3.2/qce-v4-tool/components/ui/batch-export-dialog.tsx)
4. **取结果。** 创建任务，完成后在任务页找到导出目录。选含 `chatInfo` 和 `messages` 的普通 `.json`。若拿到 `manifest.json` 与多个分块，请关掉流式选项重新导出。不要选 HTML、资源目录或把分块改名。用完关闭 QCE。

**一个会话直接做书**，把下面的 `qq.json` 换成导出的文件名。

```sh
python3 scripts/chapters.py inspect "../private/qq.json"
python3 scripts/chapters.py build "../private/qq.json" -o "../private/qq-book"
```

### 多个会话只保留文字

如果只想整理文字、节省后续处理空间，可先在 QCE 分别导出好友和群聊，再按需要的顺序指定这些普通 JSON。`extract-qq` 只读点名的文件，不连接 QQ。

```sh
python3 scripts/chapters.py extract-qq "../private/qq.json" "../private/group.json" -o "../private/text"
python3 scripts/chapters.py inspect "../private/text/001.jsonl"
python3 scripts/chapters.py build "../private/text/002.jsonl" -o "../private/group-book"
```

- 按传入顺序得到 `001.jsonl`、`002.jsonl` 和一份 `summary.json`。每份独立编号，发言人改记为 `P1`、`P2` 等。不同文件的 `P1` 可以是不同的人。清单记录各文件范围、条数、人数、去重和引用情况。
- 保留直接文字、具名 @、时间、会话类型和能核对的引用关系。跳过纯媒体、系统消息、已标记撤回的消息和嵌套转发。**正文与 @ 里仍可能出现真名和联系方式，JSONL 是明文，请勿公开。** 该操作不删除原件。
- 任一文件出错，整批不会发布半套结果。重复运行时只接受内容相同的目录。新增记录后，建议重导所需范围到新目录。避免将重叠日期、中途截取的片段或不同会话拼接在一起。脚本按单文件读取，超大 JSON 需留出足够内存。
- 后续请固定使用同一份输入。原始 JSON 和整理后的 JSONL 的编号来源不同，已有书稿需要和当时的输入配套。清单里的跳过数和未匹配引用来自原始 JSON，再读文字文件时这些记录已被过滤。

## 导出微信

**适合 Mac 上选取一段私聊或群聊。** [渡口（Dukou）](https://github.com/qzz0518/Dukou) 的说明列出 macOS 14 及以上、Mac 微信 4.1.13 起提供合并转发到其他应用的入口。以当前客户端实际显示为准。已有微信生成的 ZIP 或 TXT 可以直接读取。

1. 需要本地接收入口时，可从[渡口发布页](https://github.com/qzz0518/Dukou/releases)获取应用，在向导中启用「暂存到渡口」。
2. 在 Mac 微信打开**同一个会话**，右键一条消息选「多选」，勾选要保留的上下文，检查双方都发过文字。点击「合并转发 → 其他应用（或转发到其他应用）→ 暂存到渡口」。
3. 将暂存架上的 ZIP 拖进私人文件夹。直接选这个包，或在本机解压后只选其中的 `聊天记录.txt`。两者内容相同，只用一个即可。脚本只读包内唯一的同名 TXT，不解压图片、视频或其他附件到磁盘。

```sh
python3 scripts/chapters.py inspect "../private/wechat.zip"
python3 scripts/chapters.py build "../private/wechat.zip" -o "../private/wechat-book"
```

**群里只有一两个人在选段中说过话**，请在每条读取命令中指定 `--format wechat-group`，防止按私聊排版。以下也演示直接读取 TXT。

```sh
python3 scripts/chapters.py inspect "../private/聊天记录.txt" --format wechat-group
python3 scripts/chapters.py build "../private/聊天记录.txt" --format wechat-group -o "../private/wechat-group"
```

**选段的局限**　只包含勾选的消息。昵称相同会被合并，改名可能拆成两人。时间按 UTC+08:00 解释，只精确到分钟，同一分钟保留原顺序。文本缺少稳定消息 ID 和可校验的引用关系，不能据此判断秒级回复、完整群成员或所有历史。多行正文、转发预览和附件占位符可能有歧义，请先抽查原始文本。

**没有这个入口，或需要更长的历史**　Windows、手机或其他版本可使用自己已有的单会话 [ChatLab 0.0.2 文件](https://docs.chatlab.fun/standard/chatlab-format)，也可以把有权使用的文字按[这里的 CSV 或 JSONL 示例](formats.md#三条消息就可以开始)整理成时间、稳定发言人和正文三列。当前项目不读取微信备份或数据库，也没有一键导出微信全历史的功能。

## 检查文件

`inspect` 在本机打印结构和数字，默认不打印昵称和原话。对照客户端抽查，再决定要不要继续。运行 `build` 后双击输出目录里的 `index.html`。想要跨年故事、九图和 PDF，接着看[从导出到成书](editions.md)。

| 看哪一项 | 如何判断 |
| --- | --- |
| `first`、`last`、`messages` | 第一条和最后一条有效文字、有效文字数。纯图片等消息会被跳过。首尾日期符合预期也不保证中间没有遗漏。 |
| `kind`、`people` | `duo` 双人，`group` 群聊。`first_pos` 是每个代号第一次发言的位置，`P1` 表示最早发言者。私聊若只有一个人，先检查是否漏选了另一方。 |
| `skipped`、`duplicates` | 前者统计跳过的记录，后者统计有相同 ID 且内容一致的重复文字。无 ID 的两条相同文字会保留两次。 |
| `matched`、`unmatched` | 前者是找到目标原句的引用数量，后者是有目标 ID 却无法匹配的数量，常见于跨日期或引用图片。没有 ID 的微信片段即使两项均为零也无法复原引用。 |
| 读取失败 | 检查是否选了备份、导出清单、错误的 TXT 或多个会话的 ZIP。包内有多份聊天文本、文本超过 64 MiB 或使用特殊压缩方式时，请手动选择单份原始 UTF-8 TXT。 |

**验证范围**　用本机已有的 QQ 普通 JSON、Mac 微信合并转发 ZIP 及其中的 TXT 核对过读取和成书。不同系统的登录、迁移和导出界面以对应版本说明为准。仓库测试使用下方虚构数据，不需要真实账号。

## 两份虚构样例

在私人目录保存为 `qq.json`。这是最小结构示意。上面的 QQ 单会话命令应读到两位发言人、两条文字和一次引用。

```json
{
  "chatInfo": {"type": "private"},
  "messages": [
    {"id":"a","timestamp":1735689600000,"sender":{"uid":"sun"},"content":{"elements":[{"type":"text","data":{"text":"去看展吗"}}]}},
    {"id":"b","timestamp":1735689642000,"sender":{"uid":"moon"},"content":{"elements":[{"type":"reply","data":{"messageId":"a"}},{"type":"text","data":{"text":"好，北门见"}}]}}
  ]
}
```

在私人目录另存为 UTF-8 编码的 `聊天记录.txt`。每个昵称前有一个中点 `·`，下一行是时间。运行 `python3 scripts/chapters.py inspect "../private/聊天记录.txt"` 应得到两人、两条文字和一条跳过的图片记录。实际使用时保留微信导出的原始格式。

```txt
·小南
2025年5月6日 09:10
展览今天开门吗

·阿北
2025年5月6日 09:10
[图片]

·阿北
2025年5月6日 09:10
十点开
北门见
```

**分享前再检查一次。** 只想在本地统计时，自己在终端运行命令即可。让远程智能体阅读原文前，请先确认参与者授权和数据处理范围。不要把原文件、聊天 ZIP、文字 JSONL 或带身份的截图放进公共仓库。详见[隐私说明](../SECURITY.md)。
