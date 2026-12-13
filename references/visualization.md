# 出图和验收

## 选择交付形式

`build` 直接生成单文件 `index.html`、`report.md` 与 `figures/` 下九张 SVG。完整图册或用户要求图片、PDF 时，追加 `--album`。需要呈现原句、且获得用户许可时，先逐条审核 `quotes` 再加 `--include-quotes`。两项独立控制。网页的引文不会自动进入图册，书名、代称、日期和主题词会进入图册。

```sh
python3 "$TOOL" build "$SOURCE" --config "$BOOK" --strict --album -o "$DEST"
```

按环境选解释器。基础功能无第三方依赖。出图时优先复用已有的隔离环境，否则在私有工作区旁创建独立虚拟环境。使用本机已有的 Chromium 系浏览器可设置 `CHAPTERS_BROWSER` 为其可执行文件的绝对路径。需要下载时遵守用户对网络的限制。Linux 需要可用的中文字体，比如 Noto CJK。

```sh
python3 -m venv "$WORK/venv"
PY="$WORK/venv/bin/python"
"$PY" -m pip install "${SKILL_DIR}[album]"
"$PY" -m playwright install chromium
"$PY" "$TOOL" build "$SOURCE" --config "$BOOK" --strict --album -o "$DEST"
```

Windows 将解释器改为环境里的 `Scripts/python.exe`。若安装受限，保留可独立阅读的 HTML 与矢量图，在回复中说明缺少的文件。不要声称已经生成未产出的图册。换版本时选择新目录。

## 验收清单

- 用文件 URL 和离线浏览器打开 HTML，检查封面、年份、故事、引文、成员、九张图和页内跳转。短记录可以没有年份选择器。统计版没有故事。检查手机宽度、长名字和长消息，图表可在容器内滚动。
- 选一个年份，核对总条数及至少一个图表。年份切换按选定年份重算，跨年故事会保留上下文。群聊选一位成员，再选另一位，确认目标篇章可读，组合无内容时能重置。
- 对照书稿和来源确认摘录完整、代称方向正确、不同会话没有串入。不要把工作目录、文件指纹、审核意见、无关账号、私密原文或本机资源路径写进成品。
- `--album` 应有 `png/` 下 9 张 1800 × 2400 竖图、`contact.png`、只含这九张图的 `plates.zip` 和 9 页 `album.pdf`。打开拼图，实际渲染 PDF 复核文字、中文字体与边缘。首图在跨度超过四个自然年时按月展示，网页保留逐日视图。
- `index.html` 可单独复制。给 Markdown 时一起给 `figures/`。如要求静态托管，先确认受众与允许展示的摘录，再只发布选定成品。链接可转发，`noindex` 无法提供访问控制。
