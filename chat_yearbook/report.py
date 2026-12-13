"""Write reproducible artifacts. There is no browser runtime, template engine or service."""

from __future__ import annotations

import csv
import json
import re
import tempfile
from html import escape
from pathlib import Path

from .analysis import analyze
from .figures import figures
from .model import InputError, Transcript
from .notes import draft, validate


def _md(text):
    """Render user strings as literal Markdown, including links, mention and image syntax."""
    plain = re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", str(text))
    return re.sub(r"""[!-/:-@\[-\x60{-~]""", lambda match: f"&#{ord(match[0])};", plain)


def _csv(directory, name, header, rows):
    with (directory / name).open("w", encoding="utf-8", newline="") as fp:
        writer = csv.writer(fp, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def _tables(directory, data):
    people = data["people"]
    fields = list(next(iter(people.values())))
    _csv(
        directory,
        "people.csv",
        ["person", *fields],
        ([p, *[v[k] for k in fields]] for p, v in people.items()),
    )
    _csv(
        directory,
        "daily.csv",
        ["date", "messages", "speakers", "first", "last"],
        ([d, v["messages"], len(v["by"]), v["first"], v["last"]] for d, v in data["days"].items()),
    )
    _csv(
        directory,
        "edges.csv",
        ["from", "to", "quotes"],
        ([v["from"], v["to"], v["quotes"]] for v in data["edges"]),
    )


_HEADER = """<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="robots" content="noindex,nofollow,noarchive">
<title>{}</title>
<style>
body{{background:#fffcf6;color:#192d35;font:17px/1.8 system-ui,sans-serif;max-width:820px;margin:4vw auto;padding:0 5vw;overflow-wrap:anywhere}}
h1,h2{{line-height:1.4;font-family:Georgia,Songti SC,serif}} h1{{font-size:clamp(2rem,6vw,3.3rem);margin:0}}
h2{{margin:1.8em 0 .5em}} small, .meta{{color:#536971;font-size:14px}}
table{{width:100%;border-collapse:collapse;text-align:right;font-variant-numeric:tabular-nums;font-size:clamp(13px,2vw,16px)}}
td,th{{border-bottom:1px solid #dde4e0;padding:.5em .15em}} td:first-child,th:first-child{{text-align:left}}
blockquote{{margin:1em 0;padding-left:1.2em;border-left:3px solid #c2594d}} blockquote p{{margin:0 0 .5em;white-space:pre-wrap}}
figure{{margin:2em 0 0;border-top:1px solid #b7cac4;overflow:auto;break-inside:avoid}}
svg{{display:block;width:100%;height:auto;min-width:590px}}
@media print{{body{{margin:0;padding:0;font-size:11pt}} figure{{overflow:visible}}svg{{min-width:0}}h2{{break-after:avoid}}}}
</style>
<main>"""


def _render(data, notes, tx, plots, include_quotes):
    s = data["summary"]
    period = data["period"]
    span = f"{period['start'][:10]} — {period['end'][:10]}"
    intro = (
        f"{s['speakers']:,} 人，{s['messages']:,} 条文字，{s['days']:,} 天有记录。"
        f"其中 {s['shared_days']:,} 天有多人发言，跨人引用共 {s['quotes']:,} 次。"
    )
    title = escape(notes.title)
    html = [_HEADER.format(title), f'<p class="meta">{span}</p><h1>{title}</h1><p>{intro}</p>']
    md = [f"# {_md(notes.title)}", span, intro]
    columns = ["发言人", "文字条数", "活跃天数", "开场次数", "引用别人", "被人引用"]
    html.append(
        "<table><thead><tr>" + "".join(f"<th>{c}</th>" for c in columns) + "</tr></thead><tbody>"
    )
    rows = ["| " + " | ".join(columns) + " |", "|---|---:|---:|---:|---:|---:|"]
    ranked = sorted(data["people"].items(), key=lambda item: -item[1]["messages"])
    for p, v in ranked[:20]:
        cells = [notes.aliases[p]] + [
            f"{v[k]:,}" for k in ("messages", "days", "starts", "quotes_sent", "quotes_received")
        ]
        html.append("<tr>" + "".join(f"<td>{escape(c)}</td>" for c in cells) + "</tr>")
        rows.append("| " + " | ".join(_md(c) for c in cells) + " |")
    html.append("</tbody></table>")
    md.append("\n".join(rows))
    if len(ranked) > 20:
        html.append("<small>列出发言量前 20 位。</small>")
        md.append("列出发言量前 20 位。")

    for reading in notes.readings:
        md.extend(["## " + _md(reading.title), _md(reading.body)])
        html.append(f"<h2>{escape(reading.title)}</h2><p>{escape(reading.body)}</p>")
        if not include_quotes:
            refs = "引文编号 " + " · ".join(f"#{i}" for i in reading.lines)
            md.append(_md(refs))
            html.append(f"<small>{refs}</small>")
            continue
        html.append("<blockquote>")
        for pos in reading.lines:
            m = tx.messages[pos - 1]
            tag = f"{notes.aliases[m.who]} · {m.at.isoformat(sep=' ', timespec='seconds')[:19]} · #{pos}"
            text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "�", m.text)
            html.append(f"<small>{escape(tag)}</small><p>{escape(text)}</p>")
            md.append(
                f"> **{_md(tag)}**  \n> " + "  \n> ".join(_md(line) for line in text.splitlines())
            )
        html.append("</blockquote>")
    md.append("## 图表")
    for name, svg in plots.items():
        html.append("<figure>" + svg + "</figure>")
        md.append(f"![图 {name[:2]}](figures/{name}.svg)")
    html.append("</main></html>")
    return "\n\n".join(md) + "\n", "\n".join(html) + "\n"


def _build(directory, tx, notes, data, include_quotes):
    text = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    (directory / "metrics.json").write_bytes(text.encode())
    _tables(directory, data)
    plots = figures(data, notes.aliases)
    (directory / "figures").mkdir()
    for name, svg in plots.items():
        (directory / "figures" / f"{name}.svg").write_bytes(svg.encode())
    md, html = _render(data, notes, tx, plots, include_quotes)
    (directory / "report.md").write_bytes(md.encode())
    (directory / "report.html").write_bytes(html.encode())


def _publish(staging, dest):
    if dest.is_symlink():
        raise InputError("请使用新的输出目录。")
    if dest.exists():
        if not dest.is_dir():
            raise InputError("输出位置必须是目录。")
        # No destructive --force. Identical reruns are fine, including after cloning.
        if {f.relative_to(dest) for f in dest.rglob("*")} != {
            f.relative_to(staging) for f in staging.rglob("*")
        }:
            raise InputError("已有目录含其他文件或缺少产物，请另选输出目录。")
        for src in staging.rglob("*"):
            existing = dest / src.relative_to(staging)
            if (
                existing.is_symlink()
                or not existing.exists()
                or src.is_dir() != existing.is_dir()
                or (
                    src.is_file()
                    and (not existing.is_file() or existing.read_bytes() != src.read_bytes())
                )
            ):
                raise InputError("已有目录与本次结果不同，请另选输出目录。")
        return
    staging.rename(dest)


def export(
    transcript: Transcript, output, *, config=None, since="", until="", include_quotes=False
) -> dict:
    """Write a new directory, or verify an identical run. Return the aggregate dictionary."""
    notes = validate(
        transcript, draft(transcript) if config is None else config, since=since, until=until
    )
    if include_quotes and not notes.readings:
        raise InputError("导出原话前请在配置中明确选定引文。")
    data = analyze(transcript, since=since, until=until, terms=notes.terms)
    dest = Path(output)
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as root:
        staging = Path(root) / "report"
        staging.mkdir(mode=0o700)
        _build(staging, transcript, notes, data, include_quotes)
        _publish(staging, dest)
    return data
