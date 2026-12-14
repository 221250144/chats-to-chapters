"""Build a portable interactive reading copy. Every external input is treated as text."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import tempfile
from collections import defaultdict
from html import escape as esc
from pathlib import Path

from .analysis import _aggregate, _matches
from .manuscript import LABELS, coverage, resolve
from .model import InputError, Transcript
from .plates import select_plates
from .report import _md, _publish

ASSETS = Path(__file__).with_name("assets")
STYLES = {
    "couple": ("两个人的日历", "相处的日子", "两个人的来信", "TWO IN THE TIDE"),
    "friendship": ("同行手记", "一路聊过的事", "同行的人", "ALONG THE LINE"),
    "group": ("围桌小记", "那几年的热闹", "围坐的人", "AROUND THE TABLE"),
}


def asset(name):
    return (ASSETS / name).read_text(encoding="utf-8").strip()


def _rich(text):
    return esc(re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "�", text))


def _option(value, label):
    return f'<option value="{esc(value)}">{esc(label)}</option>'


def _cover(book, stats):
    names = book.notes.aliases
    people = list(stats["people"])
    label, _, _, en = STYLES[book.mode]
    author = (
        "　×　".join(names[k] for k in people[:2])
        if book.mode != "group"
        else f"{len(people):,} 位发言人"
    )
    dates = stats["period"]
    subtitle = f"<p>{esc(book.subtitle)}</p>" if book.subtitle else ""
    icon = asset(book.mode + ".svg")
    return f"""<header class="cover">
    <div class="cover-type"><div class="kicker"><b>{label}</b>　/　{en}</div>
    <h1>{esc(book.notes.title)}</h1>{subtitle}
    <div class="authors">{esc(author)}</div>
    <time>{dates["start"][:10].replace("-", ".")}　—　{dates["end"][:10].replace("-", ".")}</time></div>
    <div class="art">{icon}</div></header>"""


def _stats(stats):
    s = stats["summary"]
    if not s["quotes"]:
        s = {**s, "turns": sum(p["switches"] for p in stats["people"].values())}
    fields = (
        ("messages", "条文字"),
        ("days", "个有记录的日子"),
        ("longest_streak", "天连续有话"),
        ("quotes", "次跨人引用") if s["quotes"] else ("turns", "次同段换人"),
    )
    return (
        '<dl class="numbers">'
        + "".join(f"<div><dt>{label}</dt><dd>{s[key]:,}</dd></div>" for key, label in fields)
        + "</dl>"
    )


def _piece(tx, book, piece, i, include_quotes, markdown_quotes):
    messages = tx.messages
    names = book.notes.aliases
    evidence = [messages[n - 1] for n in piece.lines]
    people = piece.people or tuple(dict.fromkeys(m.who for m in evidence))
    years = list(dict.fromkeys(m.day[:4] for m in evidence))
    dates = " ".join(dict.fromkeys(m.day for m in evidence))
    first, last = evidence[0].day, evidence[-1].day
    span = first if first == last else f"{first} — {last}"
    date = span.replace("-", ".")
    role = " · ".join(esc(names[p]) for p in piece.people)
    meta = LABELS[piece.kind] + ("　/　" + role if role else "")
    html = [
        f"""<article class="story" id="story-{i}" data-kind="{piece.kind}"
        data-dates="{dates}" data-years="{" ".join(years)}" data-people="{" ".join(people)}">
        <aside><span class="order">{i:02d}</span><b>{meta}</b><time>{date}</time></aside>
        <section><h3>{esc(piece.title)}</h3><p>{esc(piece.body)}</p>"""
    ]
    md = ["## " + _md(piece.title), date, _md(piece.body)]
    stages = [(0, ""), *piece.beats]
    for j, (at, body) in enumerate(stages):
        stop = stages[j + 1][0] if j + 1 < len(stages) else piece.lines[-1] + 1
        if at:
            when = messages[at - 1].day.replace("-", ".")
            dates = " ".join(dict.fromkeys(m.day for m in evidence if at <= m.pos < stop))
            html.append(
                f'<div class="beat" data-scene="{dates}"><time>{when}</time><p>{esc(body)}</p></div>'
            )
            md.extend(["### " + when, _md(body)])
        quotes = [n for n in piece.quotes if at <= n < stop]
        if not include_quotes or not quotes:
            continue
        last_day = None
        previous = 0
        html.append('<div class="excerpt">')
        for n in quotes:
            m = messages[n - 1]
            if last_day != m.day:
                if not at or m.day != messages[at - 1].day:
                    html.append(f'<div class="stamp">{m.day.replace("-", ".")}</div>')
                last_day = m.day
            elif n != previous + 1:
                html.append('<span class="omission" aria-label="中间有省略">···</span>')
                if markdown_quotes:
                    md.append("⋯")
            previous = n
            label = names[m.who]
            clock = m.at.strftime("%H:%M:%S")
            color = (int(m.who[1:]) - 1) % 6 if book.mode == "group" else 2 if m.who == "P1" else 1
            html.append(
                f'<blockquote><div><b class="c{color}">{esc(label)}</b><time>{clock}</time></div><p>{_rich(m.text)}</p></blockquote>'
            )
            if markdown_quotes:
                md.append(
                    f"> **{_md(label)} · {m.day} {clock}**  \n> "
                    + "  \n> ".join(_md(line) for line in m.text.splitlines())
                )
        html.append("</div>")
    if piece.page:
        html.append(
            f'<a class="to-chart" data-plate="{piece.page}" href="#fig-{piece.page}">图 {piece.page:02d}　↗</a>'
        )
    html.append("</section></article>")
    return "".join(html), "\n\n".join(md)


def _shelf(tx, book, stats, include_quotes, markdown_quotes):
    if not book.pieces:
        return "", []
    articles, markdown = zip(
        *[
            _piece(tx, book, p, i, include_quotes, markdown_quotes)
            for i, p in enumerate(book.pieces, 1)
        ]
    )
    filters = []
    kinds = {p.kind for p in book.pieces}
    if len(kinds) > 1:
        for key, label in (("", "全部"), *LABELS.items()):
            if key and key not in kinds:
                continue
            filters.append(
                f'<button type="button" data-genre="{key}" aria-pressed="{"false" if key else "true"}">{label}</button>'
            )
    names = book.notes.aliases
    if book.mode == "group":
        people = "".join(_option(k, names[k]) for k in stats["people"])
        filters.append(
            f'<label>人物<select id="who">{_option("", "所有人")}{people}</select></label>'
        )
        filters.append(f'<label>与<select id="also">{_option("", "不限")}{people}</select></label>')
    contents = "".join(
        f'<a href="#story-{i}"><span>{i:02d}</span>{esc(piece.title)}</a>'
        for i, piece in enumerate(book.pieces, 1)
    )
    return (
        f"""<section id="stories" class="chapter"><div class="heading"><div>
        <div class="kicker">01　/　CHAPTERS</div><h2>{STYLES[book.mode][1]}</h2></div>
        <span id="count" aria-live="polite">{len(articles)} 篇</span></div>
        <div class="controls filters">{"".join(filters)}</div>
        <details class="contents"><summary>篇目</summary><div>{contents}</div></details>
        <p id="empty" hidden>这个选择下还没有收录故事。<button id="clear">查看全部</button></p>
        {"".join(articles)}</section>""",
        list(markdown),
    )


def _pairs(stats, book):
    if book.mode != "group":
        return ""
    edges = {(e["from"], e["to"]): e["quotes"] for e in stats["edges"]}
    active = set(stats["people"])
    labels = book.notes.aliases
    links = []
    for i, piece in enumerate(book.pieces, 1):
        if piece.kind != "pair" or not active.issuperset(piece.people):
            continue
        a, b = piece.people
        x, y = edges.get((a, b), 0), edges.get((b, a), 0)
        days = sum(a in row["by"] and b in row["by"] for row in stats["days"].values())
        detail = f"同日发言 {days:,} 天"
        if x + y:
            detail += f"　·　{esc(labels[a])} 引用{esc(labels[b])} {x:,} 次，反向 {y:,} 次"
        links.append(
            f'<a href="#story-{i}" data-duet="story-{i}"><b>{esc(labels[a])}　×　{esc(labels[b])}</b><span>{esc(piece.title)}</span><small>{detail}</small></a>'
        )
    if not links:
        return ""
    return f'<section class="duets"><h3>两人之间</h3><div>{"".join(links)}</div></section>'


def _portraits(stats, book):
    names = book.notes.aliases

    def person(p, info):
        if book.pieces and book.mode == "group":
            label = f'<button type="button" data-person="{p}">{esc(names[p])} ↗</button>'
        else:
            label = esc(names[p])
        detail = (
            f"引用他人 {info['quotes_sent']:,} 次 · 被引 {info['quotes_received']:,} 次"
            if stats["summary"]["quotes"]
            else f"发出首句 {info['first']:,} 天 · 末句 {info['last']:,} 天"
        )
        return f"""<div class="person"><h4>{label}</h4>
        <strong>{info["messages"]:,}<small> 条</small></strong><p>{info["days"]:,} 天发言 · 开场 {info["starts"]:,} 次</p>
        <p>{detail}</p></div>"""

    ranked = sorted(stats["people"].items(), key=lambda e: -e[1]["messages"])
    cards = "".join(person(p, v) for p, v in ranked[:12])
    sub = f"发言量前 12 位，共 {len(ranked)} 人" if len(ranked) > 12 else ""
    return f"""<section class="chapter"><div class="heading"><div>
        <div class="kicker">02　/　PEOPLE</div><h2>{STYLES[book.mode][2]}</h2></div><span>{sub}</span></div>
        <div class="people">{cards}</div>{_pairs(stats, book)}</section>"""


def _months(stats, peak):
    values = stats["months"]

    rows = []
    for year in stats["years"]:
        bars = []
        for m in range(1, 13):
            key = f"{year}-{m:02d}"
            n = values.get(key, {}).get("messages", 0)
            label = f"{year} 年 {m} 月 · {n:,} 条"
            bars.append(
                f'<span title="{label}" aria-label="{label}" style="--h:{100 * n / peak:.3f}%" tabindex="0"><i></i><small>{m}</small></span>'
            )
        rows.append(f'<div class="mini"><b>{year}</b>{"".join(bars)}</div>')
    return "".join(rows)


def _compare(stats, scopes):
    if len(stats["years"]) < 2:
        return ""
    years = list(stats["years"])
    peak = max(v["messages"] for v in stats["months"].values())
    panels = []
    for side, init in (("a", years[0]), ("b", years[-1])):
        choices = "".join(
            _option(y, y + " 年").replace(
                "<option ", "<option selected " if y == init else "<option "
            )
            for y in years
        )
        options = []
        for y in years:
            block = scopes[y]
            s = block["summary"]
            options.append(f"""<div data-compare-year="{y}"{"" if y == init else " hidden"}>{_months(block, peak)}
                <output class="month-value"></output><p><strong>{s["messages"]:,}</strong> 条文字 · {s["days"]:,} 天 · 开场 {s["sessions"]:,} 次</p></div>""")
        panels.append(
            f'<div class="comparison"><select aria-label="对比年份 {side.upper()}">{choices}</select>{"".join(options)}</div>'
        )
    return f"""<section id="compare" class="chapter"><div class="heading"><div>
        <div class="kicker">03　/　YEAR BY YEAR</div><h2>换一年看看</h2></div>
        <span>一月至十二月 · 共用同一刻度</span></div><div class="comparisons">{"".join(panels)}</div></section>"""


def _panels(scopes, book, plates, has_album):
    panels = defaultdict(list)
    story_map = {piece.page: (i, piece) for i, piece in enumerate(book.pieces, 1) if piece.page}
    for year, stats in scopes.items():
        hide = "" if year == "all" else " hidden"
        panels["numbers"].append(f'<div data-view="{year}"{hide}>{_stats(stats)}</div>')
        panels["people"].append(f'<div data-view="{year}"{hide}>{_portraits(stats, book)}</div>')
        for i, plate in enumerate(plates[year], 1):
            title = esc(plate.title)
            more = ""
            if i in story_map and year == "all":
                index, story = story_map[i]
                more = f'<a class="to-story" href="#story-{index}">{esc(story.title)}　↗</a>'
            panels[i].append(f"""<div data-view="{year}"{hide}>
            <div class="caption"><h3>{title}</h3><strong>{esc(plate.value)}</strong></div>
            <p>{esc(plate.body)}</p><div class="plot" tabindex="0" aria-label="{title}">{plate.svg}</div>
            <div class="view-controls">{more}<button type="button" class="expand" aria-label="放大第 {i} 图">放大查阅　⤢</button></div>
            </div>""")
    focus = """<div class="calendar-choice">
    <label>按月查看<select id="calendar-month"></select></label>
    <div id="calendar-days" role="group" aria-label="有记录的日期"></div></div>
    <button id="focus-day" hidden>单看这一天　↗</button>"""
    pages = []
    for i in range(1, 10):
        pages.append(f'<figure id="fig-{i}">{"".join(panels[i])}{focus if i == 1 else ""}</figure>')
    nav = "".join(f'<a href="#fig-{i}">{i:02d}</a>' for i in range(1, 10))
    button = '<button type="button" id="gallery">翻阅全册九图　↗</button>' if has_album else ""
    album = f"""<section id="figures" class="chapter"><div class="heading"><div>
    <div class="kicker">04　/　IN NINE PLATES</div><h2>九张图里的日常</h2></div>
    <div class="plate-links">{button}<nav class="plates" aria-label="图表目录">{nav}</nav></div></div>{"".join(pages)}</section>"""
    return "".join(panels["numbers"]), "".join(panels["people"]), album


def _lightbox(pngs):
    # Images are decoded one page at a time. Never fetch a sibling file.
    data = "".join(
        f'<template data-png="{esc(k)}">{base64.b64encode(v).decode()}</template>'
        for k, v in pngs.items()
    )
    return f"""{data}<dialog aria-label="读图" id="viewer">
    <div class="tools"><b id="counter"></b><button type="button" id="zoom">放大</button>
    <button type="button" id="save" hidden>保存图片</button><button type="button" id="close">关闭</button></div>
    <div id="frame"></div><div class="pager">
    <button type="button" id="back">← 上一张</button><output id="page-name" aria-live="polite"></output>
    <button type="button" id="next">下一张 →</button></div></dialog>"""


def _scopes(tx, book, data):
    scopes = {"all": data}
    if len(data["years"]) > 1:
        # Build each year once, using only messages already in the selected range.
        selected = tx.select(book.since, book.until)
        ranges = defaultdict(list)
        for msg in selected:
            ranges[msg.day[:4]].append(msg)
        for y, group in ranges.items():
            scopes[y] = _aggregate(
                tx, group, book.notes.terms, book.exact_terms, book.term_exclusions
            )
    return scopes


def _threads(tx, stats, book):
    """Serialize only the already displayed terms/aliases and aggregate counts."""
    words = stats["terms"][:6]
    active = [t for t in words if any(t in row["terms"] for row in stats["years"].values())]
    if not active or len(stats["months"]) < 2:
        return ""
    people = sorted(stats["people"], key=lambda p: int(p[1:]))
    people_options = "".join(_option(p, book.notes.aliases[p]) for p in people)
    word_options = "".join(_option(str(i), t) for i, t in enumerate(active))
    keys = {t: str(i) for i, t in enumerate(active)}
    counts = {
        month: {"by": row["by"], "hits": {keys[t]: v for t, v in row["terms"].items() if t in keys}}
        for month, row in stats["months"].items()
    }
    links = []
    # Link only an actual occurrence in the chapter's cited evidence, never an
    # unrelated chapter on the same day. No source strings or offsets in the page.
    for i, piece in enumerate(book.pieces, 1):
        seen = set()
        for pos in piece.lines:
            message = tx.messages[pos - 1]
            text = message.text.casefold()
            for word in active:
                if _matches(
                    text,
                    word.casefold(),
                    word in book.exact_terms,
                    book.term_exclusions.get(word, ()),
                ):
                    marker = (keys[word], message.day[:7], message.who)
                    if marker not in seen:
                        links.append([keys[word], message.day, message.who, i])
                        seen.add(marker)
    payload = json.dumps(
        {
            "months": counts,
            "stories": links,
            "match": [
                "整条匹配"
                if t in book.exact_terms
                else "已排除易混用法"
                if t in book.term_exclusions
                else "含这个词"
                for t in active
            ],
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return f"""<section id="threads" class="chapter"><div class="heading">
    <h2>这些话，后来还说吗</h2><span>每千条文字中出现的条数</span></div>
    <template id="thread-data">{esc(payload, quote=False)}</template>
    <div class="thread-picks"><label>字眼<select id="motif">{word_options}</select></label>
    <label>发言人<select id="voice">{_option("", "所有人")}{people_options}</select></label></div>
    <div id="thread-result" aria-live="polite"><p></p><div class="thread-chart"></div>
    <div class="thread-paths"></div></div></section>"""


def _window(stats):
    # Only aggregate dates and integer counts are needed to compare an arbitrary span.
    if len(stats["days"]) < 2:
        return ""
    daily = json.dumps(
        {day: info["messages"] for day, info in stats["days"].items()}, separators=(",", ":")
    )
    cards = "".join(
        f'<section class="period-card"><span>{t}</span><b></b><div><i></i></div><p></p></section>'
        for t in ("选中的日子", "其余日子")
    )
    return f"""<section id="range" class="chapter"><div class="heading">
    <h2>单看这几天</h2><button type="button" id="peak-range">回到最热闹的时候</button></div>
    <template id="by-day">{daily}</template><div class="pick-dates">
    <label>从<input id="from-day" type="date"></label><label>到<input id="to-day" type="date"></label></div>
    <p id="range-error" hidden>请选择本时段内的起止日期。</p>
    <div id="periods" aria-live="polite"><div class="period-grid">{cards}</div><div class="range-stories"></div></div></section>"""


def _reader(tx, book, scopes, plates, include_quotes, pngs, *, html_quotes):
    stats = scopes["all"]
    title = esc(book.notes.title)
    css = asset("book.css")
    js = asset("book.js")
    sha = base64.b64encode(hashlib.sha256(js.encode()).digest()).decode()
    numbers, people, album = _panels(scopes, book, plates, bool(pngs))
    shelf, chapters = _shelf(tx, book, stats, include_quotes or html_quotes, include_quotes)
    compare = _compare(stats, scopes)
    window = _window(stats)
    threads = _threads(tx, stats, book)
    options = _option("all", "全部年份") + "".join(_option(y, y + " 年") for y in list(scopes)[1:])
    select = (
        f'<select id="year" aria-label="所读年份">{options}</select>' if len(scopes) > 1 else ""
    )
    story_link = '<a href="#stories">故事</a>' if shelf else ""
    compare_link = (
        '<a href="#compare">对照</a>'
        if compare
        else (
            '<a href="#threads">对照</a>'
            if threads
            else '<a href="#range">对照</a>'
            if window
            else ""
        )
    )
    html = f"""<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow,noarchive">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'sha256-{sha}'; base-uri 'none'; form-action 'none'">
<title>{title} · 聊以成书</title><style>{css}</style></head>
<body class="{book.mode}" id="top">
<div class="bar"><nav class="wrap" aria-label="章节"><a class="brand" href="#top">聊以成书</a>
{story_link}<a href="#people">人物</a>{compare_link}<a href="#figures">九图</a>{select}</nav></div>
<main class="wrap">{_cover(book, stats)}{numbers}{shelf}<div id="people">{people}</div>{compare}{threads}{window}{album}
<footer><a href="#top">回到开头 ↑</a><span>CHATS TO CHAPTERS　/　聊以成书</span></footer>
</main>{_lightbox(pngs)}<script>{js}</script></body></html>
"""
    md = ["# " + _md(book.notes.title), _md(book.subtitle), *chapters, "## 九张图里的日常"]
    for plate in plates["all"]:
        md.extend(
            ["### " + plate.title, _md(plate.body), f"![{plate.title}](figures/{plate.key}.svg)"]
        )
    return html, "\n\n".join(v for v in md if v) + "\n"


def compose(
    tx: Transcript,
    output,
    *,
    config,
    include_quotes=False,
    html_quotes=False,
    album=False,
    story_album=False,
    strict=False,
):
    """Make an independent publication directory. Never persist the source or private notes."""
    book = resolve(tx, config)
    review = coverage(tx, book, strict=strict)
    if include_quotes and html_quotes:
        raise InputError("--html-quotes 和 --include-quotes 只能选择一个。")
    if (include_quotes or html_quotes) and not review["selected_quotes"]:
        raise InputError("书稿没有授权摘入的原句，请先选定 quotes 或去掉引文选项。")
    if story_album and not review["story_pages"]:
        raise InputError("故事图册需要至少一篇有 plate 的书稿，纯统计图册请用 --album。")
    album = album or story_album
    selected = tx.select(book.since, book.until)
    stats = _aggregate(tx, selected, book.notes.terms, book.exact_terms, book.term_exclusions)
    scopes = _scopes(tx, book, stats)
    rows = defaultdict(list)
    if len(scopes) > 1:
        for msg in selected:
            rows[msg.day[:4]].append(msg)
    stable = sorted(stats["people"], key=lambda p: -stats["people"][p]["messages"])[:5]
    plates = {
        y: select_plates(s, selected if y == "all" else rows[y], book, stable=stable)
        for y, s in scopes.items()
    }
    charts = {p.key: p.svg for p in plates["all"]}
    dest = Path(output)
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        staging = Path(tmp) / "edition"
        staging.mkdir(mode=0o700)
        (staging / "figures").mkdir()
        for name, svg in charts.items():
            (staging / "figures" / f"{name}.svg").write_bytes(svg.encode())
        pngs = {}
        if album:
            from .album import render_album

            render_album(staging, book, stats, plates["all"], with_stories=story_album)
            pngs = {name: (staging / "png" / f"{name}.png").read_bytes() for name in charts}
        html, md = _reader(tx, book, scopes, plates, include_quotes, pngs, html_quotes=html_quotes)
        (staging / "index.html").write_bytes(html.encode())
        (staging / "report.md").write_bytes(md.encode())
        _publish(staging, dest)
    return {
        **review,
        "messages": stats["summary"]["messages"],
        "album": album,
        "illustrated_pages": review["story_pages"] if story_album else [],
        "included_quotes": review["selected_quotes"] if include_quotes or html_quotes else 0,
        "markdown_quotes": review["selected_quotes"] if include_quotes else 0,
    }
