# 一起改进聊天记录分析

从全新检出开始，核心验证可以离线完成。Python 3.9 及以上直接运行。

```sh
python3 -m unittest discover -s tests -v
python3 -m scripts.reproduce
python3 -m examples.extension
```

如需检查风格，可在开发环境安装 Ruff，执行 `ruff check .` 和 `ruff format --check .`。可选模型测试通过环境变量 `YEARBOOK_TEST_MODEL` 指定本地目录。没有模型时，基础测试只跳过向量检索和向量聚类两项。

## 适合从哪里开始

| 改动 | 最小可评审内容 |
| --- | --- |
| 接入新格式 | 用 3 至 6 条虚构消息说明字段映射。给出一个错误样本，覆盖缺失字段、时间单位、转发或引用。参考 [extension.py](examples/extension.py)。 |
| 增加统计 | 先写清观测单位、分母和不能推出的结论。用能手算的样本测试边界，再扩展 JSON 或 CSV。现有字段语义变化时更新 schema 与[指标文档](docs/methods.md)。 |
| 改进片段检索 | 给出一个应该命中的片段和一个看上去相似却不应该排在前面的反例。说明是否需要外部依赖和模型。 |
| 修改图表 | 保证单人、零引用、并列和跨年数据能正常绘制。若改变 README 图，运行 `python3 -m scripts.reproduce --update`，再检查两个 SVG 的差异。 |

## 提交前

1. 用虚构对话复现问题。不要贴真实聊天、原始 ID、可识别的关系图、日志路径、模型权重或访问凭据。隐私问题按 [SECURITY.md](SECURITY.md) 处理。
2. 一个 PR 解决一个问题。更新必要的说明和回归用例。可选依赖留在对应功能中按需加载。
3. 用 `git status --short --untracked-files=all`、`git diff --cached --stat` 和 `git diff --cached` 检查准备提交的内容。此仓库默认忽略未知路径，新增模块目录请按用途细化 `.gitignore`，不要整体强制添加。
4. 修改输出或安装方式后，在新的临时目录试装 wheel，再运行 `chat-yearbook demo`。参考 [CI](.github/workflows/ci.yml)。无需把构建目录或虚拟环境放入仓库。

示例对话来自手工虚构，改动后要重新核对消息位置、示例解读和预期结果。不要把真实输入重命名成示例文件。
