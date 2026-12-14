# 一起改进 Chats to Chapters

从全新检出开始，核心验证可以离线完成。Python 3.9 及以上直接运行。

```sh
python3 -m unittest discover -s tests -v
python3 -m scripts.reproduce
python3 -m scripts.showcase
python3 scripts/build_skill.py -o out/skill.zip
python3 -m examples.extension
```

如需检查风格，可在开发环境安装 Ruff，执行 `ruff check .` 和 `ruff format --check .`。可选模型测试通过环境变量 `YEARBOOK_TEST_MODEL` 指定本地目录。没有模型时跳过两项向量测试。另有两项图册与浏览器测试按需开启。

## 测试真实安装和阅读

`tests/test_skill.py` 把 ZIP 解压到带中文和空格的临时目录。它用隔离模式从另一个目录启动脚本，逐字节核对三份示例。`scripts/build_skill.py` 只打包清单中的代码、说明、样本和资源，样本校验失败时停止。不要把未经检查的对话加入清单。

按 [README](README.md) 装好图册依赖和 Chromium 后，使用下面的命令。也可以设置 `CHAPTERS_BROWSER` 指向已有浏览器。

```sh
CHAPTERS_TEST_ALBUM=1 python -m unittest tests.test_render -v
```

修改排版或样稿后，先核对虚构数据再执行 `python -m scripts.showcase --update` 更新三本 HTML。加 `--preview` 可重建虚构样书的封面合图和九图预览。人工检查预览。只有有意修改了虚构对话或书稿时，才在人工逐句审阅后更新 `scripts/build_skill.py` 的 `SAMPLES` 哈希。

[真实手记图集](docs/gallery.md)单独维护，`showcase` 不会改写它。示例和测试仍只用虚构数据。请勿在 issue 或 PR 里附上私人网页、聊天原文或未脱敏截图。

变更 Skill 指南时，应再用一份没写过书稿的虚构数据试读。检查关系不明时是否保持中性、未授权时是否避免取原文、明确引用和同场发言是否分开、旧稿是否会被误用。结构校验无法替代内容审读。

## 适合从哪里开始

| 改动 | 最小可评审内容 |
| --- | --- |
| 接入新格式 | 用 3 至 6 条虚构消息说明字段映射。给出一个错误样本，覆盖缺失字段、时间单位、转发或引用。参考 [extension.py](examples/extension.py)。 |
| 增加统计 | 先写清观测单位、分母和不能推出的结论。用能手算的样本测试边界，再扩展 JSON 或 CSV。现有字段语义变化时更新 schema 与[指标文档](docs/methods.md)。 |
| 改进片段检索 | 给出一个应该命中的片段和一个看上去相似却不应该排在前面的反例。说明是否需要外部依赖和模型。 |
| 修改图表 | 保证单人、零引用、并列和跨年数据能正常绘制。若改变原有统计示例图，运行 `python3 -m scripts.reproduce --update`，再检查两个 SVG 的差异。 |

## 提交前

1. 用虚构对话复现问题。不要贴真实聊天、原始 ID、可识别的关系图、日志路径、模型权重或访问凭据。隐私问题按 [SECURITY.md](SECURITY.md) 处理。
2. 一个 PR 解决一个问题。更新必要的说明和回归用例。可选依赖留在对应功能中按需加载。
3. 用 `git status --short --untracked-files=all`、`git diff --cached --stat` 和 `git diff --cached` 检查准备提交的内容。此仓库默认忽略未知路径，新增模块目录请按用途细化 `.gitignore`，不要整体强制添加。
4. 修改输出或安装方式后，在新的临时目录试装 wheel，再运行 `chats-to-chapters demo` 和 `chats-to-chapters showcase`。参考 [CI](.github/workflows/ci.yml)。无需把构建目录或虚拟环境放入仓库。

示例对话来自手工虚构，改动后要重新核对消息位置、示例解读和预期结果。不要把真实输入重命名成示例文件。
