"""Nine small, independent SVG figures. Input is the public metrics dictionary."""

from __future__ import annotations

import math
from datetime import date, timedelta
from html import escape

INK = "#192d35"
MUTED = "#536971"
LINE = "#e2e7e5"
PAPER = "#fffcf6"
BLUE = "#326595"
PINK = "#b44653"
TEAL = "#23756b"
PALETTE = (TEAL, "#c2594d", "#527aa2", "#9369a6", "#d19239", "#839397")
HEAT = ("#edece7", "#f5d7ca", "#ecaa98", "#ce736b", "#a43850")
WIDTH = 820
LEFT = 34
RIGHT = WIDTH - LEFT


def short(text, n=7):
    return text if len(text) <= n else text[: n - 1] + "…"


class Figure:
    def __init__(self, number, title, subtitle):
        self.title = title
        self.items = []
        self.text(LEFT, 39, f"{number:02d}", TEAL, 17, bold=True)
        self.text(82, 40, title, INK, 23, bold=True)
        self.text(LEFT, 70, subtitle, MUTED, 15)
        self.box(LEFT, 86, RIGHT - LEFT, 1, LINE)

    def text(self, x, y, label, color=INK, size=16, anchor="start", bold=False):
        weight = ' font-weight="bold"' if bold else ""
        self.items.append(
            f'<text x="{x:g}" y="{y:g}" fill="{color}" font-size="{size}" text-anchor="{anchor}"{weight}>{escape(str(label))}</text>'
        )

    def box(self, x, y, w, h, fill, r=0, label=""):
        if w <= 0 or h <= 0:
            return
        info = f"<title>{escape(label)}</title>" if label else ""
        self.items.append(
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" rx="{r}" fill="{fill}">{info}</rect>'
        )

    def finish(self, height):
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" '
            f'width="{WIDTH}" height="{height}" role="img" aria-label="{escape(self.title)}" '
            'font-family="system-ui, PingFang SC, Microsoft YaHei, sans-serif">\n'
            f'<title>{escape(self.title)}</title><rect width="100%" height="100%" fill="{PAPER}"/>\n'
            + "\n".join(self.items)
            + "\n</svg>\n"
        )


def _calendar(data, names):
    days = data["days"]
    peak = max(day["messages"] for day in days.values())
    f = Figure(
        1, "每天说了多少话", f"每格一天，周一在上。最忙的一天有 {peak:,} 条文字，灰色表示没有记录。"
    )
    top = 119
    start, end = data["period"]["start"][:10], data["period"]["end"][:10]
    for y in range(int(start[:4]), int(end[:4]) + 1):
        year = str(y)
        first = date(y, 1, 1)
        origin = first - timedelta(days=first.weekday())
        f.text(LEFT, top + 50, year, TEAL, 16, bold=True)
        for month in range(1, 13):
            col = (date(first.year, month, 1) - origin).days // 7
            f.text(88 + col * 13, top - 6, f"{month}月", MUTED, 13)
        d = first
        while d.year == first.year:
            key = d.isoformat()
            if start <= key <= end:
                n = days.get(key, {}).get("messages", 0)
                level = min(4, math.ceil(4 * math.log1p(n) / math.log1p(peak)))
                f.box(
                    88 + (d - origin).days // 7 * 13,
                    top + d.weekday() * 13,
                    11,
                    11,
                    HEAT[level],
                    2,
                    f"{key} · {n:,} 条",
                )
            d += timedelta(days=1)
        top += 126
    f.text(
        LEFT,
        top - 1,
        f"{data['summary']['days']:,} 天有记录 · 最长连续 {data['summary']['longest_streak']:,} 天",
        INK,
        15,
    )
    f.text(592, top - 1, "少", MUTED, 14)
    for i, c in enumerate(HEAT):
        f.box(620 + i * 26, top - 14, 21, 15, c, 2)
    f.text(760, top - 1, "多", MUTED, 14)
    return f.finish(top + 24)


def _rank(data):
    return sorted(data["people"], key=lambda p: (-data["people"][p]["messages"], int(p[1:])))


def _years(data, names, stable=None):
    f = Figure(2, "每年的发言份额", "一行是一年，条宽按当年发言占比绘制。右侧是当年记录总数。")
    order = _rank(data)
    colors = PALETTE
    if data["kind"] == "duo":
        order = sorted(order, key=lambda p: int(p[1:]))
        colors = [BLUE if p == "P1" else PINK for p in order]
    elif stable:
        # Keep each member's colour as the reader moves between years.
        shown = [p for p in stable if p in order[:5]]
        remaining = [p for p in order[:5] if p not in shown]
        fixed = [PALETTE[stable.index(p)] for p in shown]
        spare = [c for c in PALETTE[:5] if c not in fixed]
        colors = fixed + spare + [PALETTE[-1]]
        order = shown + remaining + order[5:]
    cols = order[:5] + ([""] if len(order) > 5 else [])
    cell = (RIGHT - LEFT) / len(cols)
    for i, p in enumerate(cols):
        x = LEFT + i * cell
        f.box(x, 108, 12, 12, colors[i], 2)
        f.text(x + 19, 120, short(names[p], 6) if p else "其余", INK, 15)
    y = 142
    for year, stats in data["years"].items():
        f.text(LEFT, y + 20, year, MUTED)
        x = 100
        for i, p in enumerate(cols):
            n = stats["by"].get(p, 0) if p else sum(stats["by"].get(k, 0) for k in order[5:])
            w = 560 * n / stats["messages"]
            name = names.get(p, "其余")
            f.box(x, y, w, 27, colors[i], 0, f"{name} · {n:,} 条")
            if w >= len(f"{n:,}") * 11 + 18:
                f.text(x + w / 2, y + 19, f"{n:,}", "#fff", 15, "middle", True)
            x += w
        f.text(RIGHT, y + 20, f"{stats['messages']:,} 条", INK, 16, "end")
        y += 43
    return f.finish(y + 16)


def _columns(number, title, labels, values, peak_label, color):
    peak = max(values)
    biggest = labels[values.index(peak)]
    f = Figure(
        number,
        title,
        f"{biggest}{peak_label}共有 {peak:,} 条，占全部文字的 {peak / sum(values):.1%}。",
    )
    width = (RIGHT - LEFT) / len(values)
    base = 285
    max_height = 148
    for i, (label, v) in enumerate(zip(labels, values)):
        x = LEFT + i * width
        height = v / peak * max_height
        f.box(
            x + width * 0.16,
            base - height,
            width * 0.68,
            height,
            color if v == peak else "#a9cbc6",
            2,
            f"{label} · {v:,} 条",
        )
        if len(values) <= 8 or v == peak and i == values.index(peak):
            f.text(
                max(70, min(RIGHT - 35, x + width / 2)),
                base - height - 9,
                f"{v:,}",
                INK,
                14,
                "middle",
            )
        f.text(x + width / 2, base + 24, label, MUTED, 14, "middle")
    f.box(LEFT, base, RIGHT - LEFT, 1, MUTED)
    return f.finish(333)


def _day_ends(data, names):
    days = data["summary"]["days"]
    f = Figure(
        5,
        "每天的第一句和最后一句",
        f"在 {days:,} 个有记录的日子里，左侧是第一句，右侧是最后一句。按发言量列出前十位。",
    )
    f.text(330, 118, "第一句", BLUE, 15, "end", True)
    f.text(490, 118, "最后一句", PINK, 15, bold=True)
    y = 140
    for p in _rank(data)[:10]:
        f.text(410, y + 16, short(names[p]), INK, 16, "middle")
        for key, x, c in (("first", 330, BLUE), ("last", 490, PINK)):
            n = data["people"][p][key]
            w = 221 * n / days
            left = key == "first"
            f.box(x - w if left else x, y, w, 20, c, 3)
            f.text(
                x - w - 9 if left else x + w + 9,
                y + 16,
                f"{n:,} 天",
                c,
                15,
                "end" if left else "start",
            )
        y += 37
    return f.finish(y + 12)


def _bars(data, names, metric, number, title, subtitle, color, unit, *, divisor=1):
    f = Figure(number, title, subtitle)
    values = [(p, data["people"][p][metric]) for p in _rank(data)[:10]]
    if divisor != 1:
        values = [(p, v / divisor if v is not None else None) for p, v in values]
    peak = max([v or 0 for _, v in values] + [1])
    y = 110
    for p, v in values:
        f.text(LEFT, y + 17, short(names[p], 9))
        f.box(200, y, 452, 21, LINE, 3)
        if v is not None:
            f.box(200, y, v / peak * 452, 21, color, 3)
        value = f"{v:,.2f}".rstrip("0").rstrip(".") if v is not None else ""
        f.text(RIGHT, y + 17, value + " " + unit if value else "—", INK, 16, "end", True)
        y += 37
    return f.finish(y + 12)


def _matrix(data, names):
    nameset = _rank(data)[:8]
    n = len(nameset)
    edges = {(e["from"], e["to"]): e["quotes"] for e in data["edges"]}
    peak = max([v for (a, b), v in edges.items() if a in nameset and b in nameset] + [1])
    f = Figure(
        8,
        "谁引用了谁",
        f"行是引用者，列是原作者。全部 {sum(edges.values()):,} 次跨人引用，矩阵展示发言量前八位。",
    )
    left = 190
    cell = (RIGHT - left) / n
    for i, p in enumerate(nameset):
        f.text(
            left + (i + 0.5) * cell,
            121,
            short(names[p], min(10, int(cell // 15))),
            MUTED,
            14,
            "middle",
        )
        y = 138 + i * 45
        f.text(LEFT, y + 25, short(names[p], 9))
        for j, q in enumerate(nameset):
            v = edges.get((p, q), 0)
            color = HEAT[math.ceil(4 * math.sqrt(v / peak))] if p != q else PAPER
            f.box(left + j * cell, y, cell - 4, 41, color, 4, f"{names[p]} → {names[q]} · {v:,} 次")
            f.text(
                left + (j + 0.5) * cell - 2,
                y + 26,
                "—" if p == q else f"{v:,}",
                "#fff" if color == HEAT[4] else INK,
                15,
                "middle",
                bool(v),
            )
    return f.finish(158 + n * 45)


def _motifs(data, names):
    if not data["terms"]:
        return _bars(
            data,
            names,
            "echoes",
            9,
            "说了一句相同的话",
            "同段内紧随另一人，且文字相同。按发言量列出前十位。",
            PINK,
            "次",
        )
    terms = data["terms"][:6]
    f = Figure(9, "同一个词，隔年再看", "每千条文字中包含该词的消息数。展示配置中的前六个词。")
    step = (RIGHT - 115) / len(terms)
    y = 136
    for i, t in enumerate(terms):
        f.text(115 + step * (i + 0.5), 118, short(t, min(12, int(step // 17))), MUTED, 15, "middle")
    values = [
        [1000 * sum(bucket["terms"].get(t, {}).values()) / bucket["messages"] for t in terms]
        for bucket in data["years"].values()
    ]
    peak = max(max(row) for row in values) or 1
    for year, row in zip(data["years"], values):
        f.text(LEFT, y + 25, year)
        for i, v in enumerate(row):
            x = 115 + i * step
            f.box(x, y, step - 5, 39, "#e8f1ee", 2)
            f.box(x, y + 35, v / peak * (step - 5), 4, TEAL, 1)
            f.text(x + (step - 5) / 2, y + 24, f"{v:.1f}", TEAL, 16, "middle", True)
        y += 47
    return f.finish(y + 16)


def figures(data: dict, aliases=None, *, stable=None):
    names = {p: (aliases or {}).get(p, p) for p in data["people"]}
    minutes = data.get("time_precision") == "minute"
    return {
        "01-calendar": _calendar(data, names),
        "02-years": _years(data, names, stable),
        "03-hours": _columns(
            3, "一天里的聊天时间", [f"{v:02d}" for v in range(24)], data["hours"], " 时段", TEAL
        ),
        "04-week": _columns(
            4, "一周里的聊天时间", ["周" + w for w in "一二三四五六日"], data["weekdays"], "", PINK
        ),
        "05-first-last": _day_ends(data, names),
        "06-starts": _bars(
            data,
            names,
            "starts",
            6,
            "谁常开启一段对话",
            "跨日或间隔至少半小时后重新计数。按发言量列出前十位。",
            TEAL,
            "段",
        ),
        "07-gaps": _bars(
            data,
            names,
            "median_gap_seconds",
            7,
            "换人发言的间隔",
            "按记录的分钟刻度计算间隔中位数。同一分钟记作 0 分钟。"
            if minutes
            else "同一段内，前一句来自他人时的间隔中位数。按发言量列出前十位。",
            BLUE,
            "分钟" if minutes else "秒",
            divisor=60 if minutes else 1,
        ),
        "08-quotes": _matrix(data, names),
        "09-motifs": _motifs(data, names),
    }
