"""Mode-specific reading plates. All values are computed inside the current date slice.

No automatically mined word, manuscript text, platform ID or message string is
exposed by these functions. Only the writer's display names and terms can appear.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from datetime import date, timedelta
from html import escape

from .analysis import starts_session
from .figures import BLUE, HEAT, INK, LEFT, LINE, MUTED, PINK, RIGHT, TEAL, Figure, figures, short
from .insights import captions, observations


@dataclass(frozen=True)
class Plate:
    key: str
    svg: str
    title: str
    value: str
    body: str
    note: str


def _date(d):
    return d.replace("-", ".")


def _label(name):
    return short(name, 7)


def _pair_histogram(num, label, title, sub, bins, series, names, headline, value, body, note):
    f = Figure(num, title, sub)
    keys = list(series)
    colors = (BLUE, PINK)
    maximum = max(1, *(max(row) for row in series.values()))
    step = (RIGHT - LEFT) / len(bins)
    width = step * 0.76 / len(keys)
    for i, p in enumerate(keys):
        f.box(LEFT + i * 310, 108, 16, 16, colors[i], 3)
        f.text(60 + i * 310, 122, _label(names[p]), INK, 18)
        for j, v in enumerate(series[p]):
            x = LEFT + (j + 0.12) * step + i * width
            h = 165 * v / maximum
            f.box(x, 340 - h, width - 2, h, colors[i], 2, f"{names[p]} · {bins[j]} · {v:,}")
            if v and width > len(f"{v:,}") * 10 + 3:
                f.text(x + width / 2 - 1, 332 - h, f"{v:,}", colors[i], 15, "middle", True)
    for j, text in enumerate(bins):
        f.text(LEFT + (j + 0.5) * step, 367, text, MUTED, 16, "middle")
    f.box(LEFT, 340, RIGHT - LEFT, 1, MUTED)
    return Plate(f"{num:02d}-{label}", f.finish(394), headline, value, body, note)


def _share(fraction, digits=1):
    """Keep ties distinct from narrow leads, even when rounding hides a single message."""
    if fraction != 0.5 and abs(fraction - 0.5) <= 0.005:
        digits = 2
    label = f"{fraction:.{digits}%}"
    if fraction != 0.5 and label == f"{0.5:.{digits}%}":
        return "＞50%" if fraction > 0.5 else "＜50%"
    return label


def _two_circles(data, names):
    a, b = names
    total = data["summary"]["days"]
    f = Figure(4, "一天的两端", "每个有文字的自然日各取首条和末条，包含只有一人发言的日子。")
    for x, field, title in [(213, "first", "第一句"), (607, "last", "最后一句")]:
        n = data["people"][a][field]
        part = 100 * n / total
        f.text(x, 128, title, INK, 19, "middle", True)
        for color, amount in ((PINK, 100), (BLUE, part)):
            f.items.append(
                f'<circle cx="{x}" cy="240" r="81" stroke="{color}" stroke-width="25" fill="none" pathLength="100" stroke-dasharray="{amount:g} 100" transform="rotate(-90 {x} 240)"/>'
            )
        share = _share(n / total, 0)
        f.text(x, 237, share, BLUE, 26 if len(share) > 4 else 32, "middle", True)
        f.text(x, 266, _label(names[a]), BLUE, 16, "middle")
        for offset, person, color, count in [(-11, a, BLUE, n), (11, b, PINK, total - n)]:
            f.text(
                x + offset,
                380,
                f"{short(names[person], 5)} {count:,} 天",
                color,
                15,
                "end" if offset < 0 else "start",
            )
    mixed = sum(row["first"] != row["last"] for row in data["days"].values())
    both = data["summary"]["shared_days"]
    return Plate(
        "04-ends",
        f.finish(407),
        "谁先开口，谁说到最后",
        f"{mixed:,} 天",
        f"两个人都发过言的日子有 {both:,} 天。其中 {mixed:,} 天，一人开头，另一人收尾。",
        f"在 {total:,} 个有记录的日子里，{_label(names[a])} 收尾 {data['people'][a]['last']:,} 天，{_label(names[b])} 收尾 {data['people'][b]['last']:,} 天。",
    )


def _late(messages):
    closing = {}
    for m in messages:
        closing[m.at.toordinal() - int(m.at.hour < 4)] = m.at
    values = Counter((v.hour - 4) % 24 for v in closing.values())
    now = len(closing)
    f = Figure(3, "最后一条文字落在哪个小时", "凌晨四点换日。横轴从清晨读到次日凌晨，数字为天数。")
    peak = max(values, key=values.get)
    base = 304
    for i in range(24):
        n = values[i]
        x = LEFT + i * 31.3
        h = 163 * n / values[peak]
        f.box(
            x + 2,
            base - h,
            26,
            h,
            PINK if i == peak else "#dfa46e" if i >= 18 else "#adbfc5",
            3,
            f"{(i + 4) % 24:02d} 时 · {n:,} 天",
        )
        if i % 2 == 0:
            f.text(x + 15, 333, f"{(i + 4) % 24:02d}", MUTED, 16, "middle")
        if i == peak:
            f.text(min(752, max(x + 15, 65)), base - h - 10, f"{n:,}", INK, 16, "middle", True)
    f.box(LEFT, base, RIGHT - LEFT, 1, MUTED)
    midnight = sum(n for i, n in values.items() if i >= 20)
    evenings = sum(n for i, n in values.items() if i >= 18)
    high = (peak + 4) % 24
    return Plate(
        "03-closing",
        f.finish(365),
        "零点以后的最后一句" if midnight else "这一天说到几点",
        f"{midnight:,} 天" if midnight else f"{high:02d} 时",
        f"按凌晨四点换日，共有 {now:,} 天留下文字。末条落在 {high:02d} 点这一小时的有 {values[peak]:,} 天，数量{'并列' if list(values.values()).count(values[peak]) > 1 else ''}最多。",
        f"末条在晚上十点到次日凌晨四点前的有 {evenings:,} 天，占 {evenings / now:.1%}。",
    )


def _returns(data, names):
    days = list(data["days"])
    if len(days) < 2:
        return None
    gaps = [
        ((date.fromisoformat(b) - date.fromisoformat(a)).days - 1, a, b)
        for a, b in zip(days, days[1:])
    ]
    gaps = sorted((g for g in gaps if g[0]), key=lambda g: -g[0])
    if not gaps:
        return None
    n, start, end = gaps[0]
    f = Figure(3, "隔多久又有了消息", "相邻两个有记录日期之间的空白天数，右侧是再开口的人。")
    for i, (count, a, b) in enumerate(gaps[:6]):
        y = 120 + i * 47
        f.text(LEFT, y + 16, _date(a) + "  →  " + _date(b), MUTED, 16)
        f.box(278, y, 258, 20, LINE, 3)
        f.box(278, y, 258 * count / n, 20, TEAL, 3)
        f.text(620, y + 16, f"{count:,} 天", INK, 16, "end", True)
        f.text(RIGHT, y + 16, _label(names[data["days"][b]["first"]]), TEAL, 17, "end")
    who = _label(names[data["days"][end]["first"]])
    return Plate(
        "03-return",
        f.finish(135 + 47 * min(6, len(gaps))),
        "隔了一阵，又聊起来",
        f"{n:,} 天",
        f"{_date(start)} 之后，记录里有 {n:,} 个空白日。到 {_date(end)}，最先出现的是{who}。",
        f"那天共留下 {data['days'][end]['messages']:,} 条文字。整份所选记录有 {len(gaps):,} 处这样的间隔。",
    )


def _busy(messages):
    queue = deque()
    best = 0
    hour = timedelta(hours=1)
    for i, m in enumerate(messages):
        while queue and m.at - queue[0].at >= hour:
            queue.popleft()
        queue.append(m)
        if len(queue) > best:
            best = len(queue)
            start = i - best + 1
    section = messages[start : start + best]
    origin = section[0].at
    people = Counter(m.who for m in section)
    duration = (section[-1].at - origin).total_seconds()
    # Preserve the rolling-hour statistic and give a short burst a readable scale.
    if duration < 12 * 60:
        step, unit, label = 60, "一分钟", "前十二分钟"
    elif duration < 30 * 60 and not section[0].minute_precision:
        step, unit, label = 150, "两分半", "前半小时"
    else:
        step, unit, label = 300, "五分钟", "这一个小时"
    counts = Counter(int((m.at - origin).total_seconds() // step) for m in section)
    subtitle = f"每根柱子代表{unit}。" + (
        "这一小时的文字都集中在这里。" if step < 300 else "横轴是各段起始时刻。"
    )
    f = Figure(3, label + "的发言", subtitle)
    for i in range(12):
        x = LEFT + i * 62.6
        h = 152 * counts[i] / max(counts.values())
        minute = (origin.hour * 60 + origin.minute + i * step // 60) % 1440
        t = (
            f"+{i * step // 60}:{(i * step) % 60:02d}"
            if step == 150
            else f"{minute // 60:02d}:{minute % 60:02d}"
        )
        f.box(
            x + 7,
            292 - h,
            48,
            h,
            TEAL if counts[i] == max(counts.values()) else "#9bbfbb",
            3,
            f"{t} 起 · {counts[i]:,} 条",
        )
        f.text(x + 31, 283 - h, f"{counts[i]:,}", TEAL, 15, "middle", True)
        f.text(x + 31, 319, t, MUTED, 14, "middle")
    f.box(LEFT, 292, RIGHT - LEFT, 1, MUTED)
    return Plate(
        "03-hourglass",
        f.finish(342),
        "最热闹的一个小时",
        f"{best:,} 条",
        f"从 {origin:%Y.%m.%d} {section[0].clock} 开始的一小时里，有 {len(people):,} 位成员说过话。",
        f"其中 {sum(v > 1 for v in people.values()):,} 人不止一次开口。图中最密的{unit}留下 {max(counts.values()):,} 条文字。",
    )


def _day_pairs(data, names):
    order = sorted(data["people"], key=lambda p: -data["people"][p]["messages"])[:8]
    if len(order) < 2:
        return None
    present = {p: {d for d, info in data["days"].items() if p in info["by"]} for p in order}
    pairs = {
        (p, q): len(present[p] & present[q]) for i, p in enumerate(order) for q in order[i + 1 :]
    }
    a, b = max(pairs, key=pairs.get)
    high = pairs[a, b]
    if not high:
        return None
    f = Figure(6, "在同一天出现", "按发言量列出前八位。交叉处为两人都发过文字的天数。")
    step = (RIGHT - 181) / len(order)
    for j, q in enumerate(order):
        f.text(
            181 + (j + 0.5) * step,
            124,
            short(names[q], min(7, int(step // 16))),
            MUTED,
            15,
            "middle",
        )
    for i, p in enumerate(order):
        y = 143 + i * 43
        f.text(LEFT, y + 24, _label(names[p]), INK, 16)
        for j, q in enumerate(order):
            if i == j:
                continue
            x = 181 + j * step
            n = pairs.get((p, q), pairs.get((q, p)))
            color = HEAT[math.ceil(4 * math.sqrt(n / high))]
            f.box(x, y, step - 4, 39, color, 4, f"{names[p]} · {names[q]} · {n:,} 天")
            f.text(
                x + step / 2 - 2,
                y + 25,
                f"{n:,}",
                "#fff" if color == HEAT[-1] else INK,
                16,
                "middle",
                True,
            )
    return Plate(
        "06-shared",
        f.finish(152 + len(order) * 43),
        "常在同一天碰头",
        f"{high:,} 天",
        f"{_label(names[a])} 和{_label(names[b])} 在 {high:,} 个相同的日期里都说过话。",
        f"图中共有 {len(pairs):,} 对成员，其中 {sum(v > 0 for v in pairs.values()):,} 对曾在同一天发言。",
    )


def _switches(messages, names):
    # Difference between adjacent messages, never response time unless a link exists.
    minutes = messages[0].minute_precision
    limits = (60, 120, 180, 300, 600) if minutes else (1, 10, 30, 60, 300)
    series = {p: [0] * (len(limits) + 1) for p in names}
    for i, m in enumerate(messages):
        if i == 0:
            continue
        prev = messages[i - 1]
        if m.who == prev.who or starts_session(prev, m):
            continue
        delta = (m.at - prev.at).total_seconds()
        j = sum(delta >= limit for limit in limits)
        series[m.who][j] += 1
    count = sum(sum(v) for v in series.values())
    if not count:
        return None
    if minutes:
        same = sum(values[0] for values in series.values())
        return _pair_histogram(
            7,
            "switches",
            "换人说话时，隔了几分钟",
            "按消息标出的分钟数相减，颜色代表后一句的作者。",
            ["同一分钟", "1 分", "2 分", "3–4 分", "5–9 分", "10–29 分"],
            series,
            names,
            "同一分钟里的接话",
            f"{same / count:.1%}",
            f"同一段里换人说话 {count:,} 次，其中 {same:,} 次两句话的时间标在同一分钟。",
            "原始记录只保留到分钟，两句之间的实际时长无法确定。",
        )
    fast = sum(sum(values[:4]) for values in series.values())
    return _pair_histogram(
        7,
        "switches",
        "换人说话时，隔了多久",
        "每段内相邻两条按后一句的作者分组，柱高为次数。",
        ["不足1秒", "1–9秒", "10–29秒", "30–59秒", "1–4分", "5–29分"],
        series,
        names,
        "一句接一句",
        f"{fast / count:.1%}",
        f"同一段里，换人说话有 {count:,} 次。其中 {fast:,} 次，两句话之间不到一分钟。",
        f"有 {sum(v[0] for v in series.values()):,} 次，两条消息的时间相差不到一秒。",
    )


def _smiles(messages, names):
    pattern = re.compile(r"(?:哈哈|嘻嘻|嘿嘿|笑死|😂|🤣|😆)")
    cells = {p: [[0, 0], [0, 0]] for p in names}
    last = False
    for i, m in enumerate(messages):
        yes = bool(pattern.search(m.text))
        if i and messages[i - 1].who != m.who and not starts_session(messages[i - 1], m):
            cells[m.who][int(last)][0] += int(yes)
            cells[m.who][int(last)][1] += 1
        last = yes
    if min(cell[1] for p in cells for cell in cells[p]) < 5:
        return None
    f = Figure(
        8, "笑声，轮到另一人", "只看同段换人时的下一条。浅色为上句未含笑声，深色为上句含笑声。"
    )
    all_hits = all_previous = 0
    for i, (p, rows) in enumerate(cells.items()):
        for j, (n, count) in enumerate(rows):
            y = 125 + 120 * i + j * 45
            f.text(LEFT, y + 19, _label(names[p]) if j == 0 else "↳", INK, 18)
            f.box(188, y, 402, 24, LINE, 3)
            f.box(188, y, 402 * n / count, 24, [["#b5cede", BLUE], ["#ebbdc3", PINK]][i][j], 3)
            f.text(RIGHT, y + 18, f"{n:,} / {count:,}　{n / count:.1%}", INK, 16, "end", True)
            if j:
                all_hits += n
                all_previous += count
    return Plate(
        "08-laughter",
        f.finish(358),
        "上一句笑了，下一句呢",
        f"{all_hits:,} 次",
        f"前一句有笑声的 {all_previous:,} 次换人里，下一条也出现笑声的占 {all_hits / all_previous:.1%}。",
        "这里认的是文字里的哈哈、嘻嘻、嘿嘿、笑死和三种笑脸符号。",
    )


def _voices(messages, names, num=6):
    series = {p: [0] * 6 for p in names}
    for m in messages:
        series[m.who][m.at.hour // 4] += 1
    totals = [sum(s[i] for s in series.values()) for i in range(6)]
    highest = [i for i, v in enumerate(totals) if v == max(totals)]

    def span(n):
        return f"{4 * n:02d}–{4 * n + 4:02d} 时"

    peaks = [
        f"{_label(names[p])} 的高峰在 {span(s.index(max(s)))}"
        if s.count(max(s)) == 1
        else f"{_label(names[p])} 有 {s.count(max(s))} 个时段并列最多"
        for p, s in series.items()
    ]
    return _pair_histogram(
        num,
        "voices",
        "两个人各自的作息",
        "按四小时分段，纵向比较两个人在同一时段的文字条数。",
        [span(i) for i in range(6)],
        series,
        names,
        "一天里的交集",
        f"{max(totals):,} 条",
        f"文字最多的时段是 {span(highest[0])}，占全部记录的 {max(totals) / len(messages):.1%}。"
        if len(highest) == 1
        else f"共有 {len(highest)} 个时段并列最多，每段都占全部记录的 {max(totals) / len(messages):.1%}。",
        "，".join(peaks) + "。",
    )


def _words(data, names, book):
    terms = data["terms"][:6]
    if not terms:
        return None
    exact = set(book.exact_terms)
    counts = {t: Counter() for t in terms}
    for row in data["years"].values():
        for term in terms:
            counts[term].update(row["terms"].get(term, {}))
    if not any(counts.values()):
        return None
    peak = max(sum(n.values()) for n in counts.values())
    t = max(terms, key=lambda k: sum(counts[k].values()))
    f = Figure(
        9,
        "熟悉的字眼，谁也说过",
        "同一条最多计一次。带 ＝ 的词只匹配整条，带 * 的词剔除了易混用法。"
        if book.term_exclusions
        else "每条最多计一次。带 ＝ 的词只匹配整条，其余按文字包含统计。"
        if exact
        else "按包含这个词的消息数统计，同一条里说几次都计一条。",
    )
    group = book.mode == "group"
    people = list(names)
    colors = {p: (BLUE if p == "P1" else PINK) for p in people}
    for i, p in enumerate(people[:2] if not group else []):
        f.box(235 + 223 * i, 110, 15, 15, colors[p], 3)
        f.text(259 + 223 * i, 124, _label(names[p]), INK, 17)
    if group:
        f.text(226, 124, "出现条数", TEAL, 17)
        f.text(RIGHT, 124, "发言人数", MUTED, 17, "end")
    for i, k in enumerate(terms):
        y = 150 + i * 49
        f.text(
            LEFT,
            y + 19,
            ("＝ " if k in exact else "* " if k in book.term_exclusions else "") + short(k, 9),
            INK,
            18,
        )
        x = 225
        row = counts[k]
        for p, count in [(None, sum(row.values()))] if group else [(p, row[p]) for p in people]:
            w = 366 * count / peak
            f.box(
                x,
                y,
                w,
                26,
                TEAL if group else colors[p],
                2,
                f"{names[p] if p else '合计'} · {count:,} 条",
            )
            x += w
        if group:
            f.text(660, y + 19, f"{sum(row.values()):,}", TEAL, 17, "end")
            f.text(RIGHT, y + 19, f"{len(row):,} 人", INK, 17, "end", True)
        else:
            for j, p in enumerate(people):
                f.text(684 + 102 * j, y + 19, f"{row[p]:,}", colors[p], 17, "end", True)
    shared = sum(len(v) > 1 for v in counts.values())
    unit = "整条都是" if t in exact else "提到"
    months = sum(t in row["terms"] for row in data["months"].values())
    return Plate(
        "09-words",
        f.finish(154 + 49 * len(terms)),
        "那些熟悉的字眼",
        f"{peak:,} 条",
        f"有 {peak:,} 条文字{unit}「{short(t, 12)}」，分布在 {months:,} 个月里。",
        f"图里的 {len(terms)} 个词中，有 {shared} 个至少两个人用过。",
    )


def _lengths(messages):
    keys = ["1 字", "2–4 字", "5–9 字", "10–19 字", "20–49 字", "50 字以上"]
    sizes = [sum(not c.isspace() for c in m.text) for m in messages]
    values = Counter(sum(n >= limit for limit in (2, 5, 10, 20, 50)) for n in sizes)
    peak = max(values, key=values.get)
    f = Figure(9, "长话，短话", "每一条按去掉空格与换行后的字符数分组，标点也算在内。")
    for i, k in enumerate(keys):
        x = LEFT + i * 125
        h = 147 * values[i] / values[peak]
        f.box(x + 15, 290 - h, 94, h, TEAL if i == peak else "#a7c9c0", 4)
        f.text(x + 62, 280 - h, f"{values[i]:,}", INK, 16, "middle", True)
        f.text(x + 62, 321, k, MUTED, 16, "middle")
    return Plate(
        "09-length",
        f.finish(359),
        "要说几个字",
        f"{max(sizes):,} 字",
        f"最长的一条有 {max(sizes):,} 字。短到只有一个字的共有 {values[0]:,} 条。",
        f"全部文字中，少于十个字的占 {sum(n < 10 for n in sizes) / len(sizes):.1%}。",
    )


def _balance(data, names):
    a, b = names
    buckets = data["years"] if len(data["years"]) > 1 else data["months"]
    if len(buckets) < 2:
        return None
    parts = []
    for key, bucket in buckets.items():
        n = bucket["by"].get(a, 0)
        total = bucket["messages"]
        parts.append((key, n / total, 2 * n - total))
    # Keep the normal scale for most books. If the whole series is close to
    # a draw, show the signed difference in messages and label both units.
    peak = max(abs(gap) for _, _, gap in parts)
    close = peak > 0 and all(abs(gap) * 50 <= buckets[k]["messages"] for k, _, gap in parts)
    subject = _label(names[a])
    if close:
        subtitle = f"虚线为平分。纵轴为{subject}比对方多发的条数，百分数为其发言份额。"
    else:
        subtitle = f"虚线为平分。百分数为{subject}的发言份额。"
    f = Figure(6, "谁发的文字更多", subtitle)
    f.items.append(
        '<path d="M34 230H786" stroke="#7b8587" stroke-width="1.5" stroke-dasharray="5 6"/>'
    )
    f.text(LEFT, 119, subject, BLUE, 17, bold=True)
    f.text(LEFT, 338, _label(names[b]), PINK, 17, bold=True)
    f.text(LEFT, 221, "相差 0 条" if close else "50%", MUTED, 14)
    step = 583 / (len(parts) - 1)
    points = []
    for i, (_, frac, gap) in enumerate(parts):
        x = 167 + i * step
        y = 230 - (76 * gap / peak if close else 204 * (frac - 0.5))
        points.append((x, y))
    path = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
    f.items.append(f'<polyline points="{path}" fill="none" stroke="#809397" stroke-width="3"/>')
    # Distribute labels evenly while always retaining the two endpoints.
    last = len(parts) - 1
    n_labels = last // math.ceil(68 / step)
    labels = {round(i * last / n_labels) for i in range(n_labels + 1)}
    for i, ((x, y), (key, frac, gap)) in enumerate(zip(points, parts)):
        color = BLUE if gap > 0 else PINK if gap < 0 else MUTED
        label = _share(frac, 2 if close else 1)
        margin = f"{gap:+,} 条" if gap else "持平"
        f.items.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5.5" fill="{color}"><title>{key} · {escape(names[a])} {label} · {margin}</title></circle>'
        )
        if i in labels:
            f.text(x, 368, key if len(key) == 4 else f"{int(key[-2:])}月", MUTED, 15, "middle")
            f.text(x, y + 22 if gap < 0 else y - 12, label, color, 15, "middle", True)
            if close:
                f.text(x, y + 40 if gap < 0 else y - 30, margin, color, 14, "middle")
    leads = [g for _, _, g in parts if g]
    count = sum(u * v < 0 for u, v in zip(leads, leads[1:]))
    low = min(range(len(parts)), key=lambda i: parts[i][1])
    high = max(range(len(parts)), key=lambda i: parts[i][1])
    if low == high:
        verdict = f"{subject}在这 {len(parts)} 期都占 {_share(parts[low][1])}。"
    elif close:
        tight = min(abs(gap) for _, _, gap in parts)
        verdict = f"{len(parts)} 期里，双方最多只差 {peak:,} 条文字。" + (
            f"最接近的一期相差 {tight:,} 条。" if tight else "有的时段两个人发得一样多。"
        )
    else:
        start, end = sorted((low, high))
        verdict = f"{_date(parts[start][0])}，{subject}发出的文字占 {_share(parts[start][1])}。到了 {_date(parts[end][0])}，这一比例是 {_share(parts[end][1])}。"
        if start > 0 and end < len(parts) - 1 and parts[0][1] == parts[-1][1]:
            verdict += f"首尾两期都是 {_share(parts[0][1])}。"
    near = min(parts, key=lambda row: abs(row[1] - 0.5))
    return Plate(
        "06-balance",
        f.finish(391),
        "有时换个人多说些" if count else "两个人各说了多少",
        f"{count:,} 次换边" if count else f"{len(parts)} 期",
        verdict,
        f"{_date(near[0])}最接近平分，{subject}占 {_share(near[1])}。"
        + (
            f"正数表示{subject}多发的条数，负数表示少发的条数。"
            if close
            else "发言量相等的时段不计换边。"
        ),
    )


def _timeline(data, names, book):
    """Two dated dots per term: find first use by each person without inferring transmission."""
    # Uses monthly buckets; no text search outside the reviewed words.
    terms = data["terms"][:6]
    first = defaultdict(dict)
    for month, bucket in data["months"].items():
        for t in terms:
            for p in bucket["terms"].get(t, {}):
                first[t].setdefault(p, month)
    shared = [t for t in terms if len(first[t]) == 2]
    if not shared:
        return None
    a, b = names
    f = Figure(
        8,
        "第一次写下这些字眼的月份",
        "只看两人都用过的词。＝ 表示整条匹配，* 表示剔除了易混用法。"
        if book.term_exclusions
        else "只看这份记录里两人都用过的词。带 ＝ 的词只匹配整条。"
        if book.exact_terms
        else "只看这份记录里两人都用过的词，各取最早出现的月份。",
    )
    for x, p, c in [(304, a, BLUE), (495, b, PINK)]:
        f.text(x, 124, _label(names[p]), c, 17, "middle", True)
    f.text(RIGHT, 124, "相隔", MUTED, 16, "end")
    gaps = {}
    for i, t in enumerate(shared):
        y = 144 + 44 * i
        first_a, first_b = first[t][a], first[t][b]
        months = abs(
            (int(first_a[:4]) - int(first_b[:4])) * 12 + int(first_a[5:]) - int(first_b[5:])
        )
        gaps[t] = months
        f.text(
            LEFT,
            y + 22,
            ("＝ " if t in book.exact_terms else "* " if t in book.term_exclusions else "")
            + short(t, 9),
            INK,
            18,
        )
        for x, s, c, bg in [(304, first_a, BLUE, "#e4eef4"), (495, first_b, PINK, "#f6e5e5")]:
            f.box(x - 85, y, 170, 33, bg, 4)
            f.text(x, y + 23, _date(s), c, 18, "middle", True)
        f.text(RIGHT, y + 22, f"{months} 个月" if months else "同月", INK, 17, "end")
    t = max(gaps, key=gaps.get)
    return Plate(
        "08-first-use",
        f.finish(152 + 44 * len(shared)),
        "后来，两个人都这样说",
        f"{len(shared)} 个词",
        f"「{short(t, 12)}」第一次出现在{_label(names[a])} 的文字里，是 {_date(first[t][a])}。{_label(names[b])} 这边是 {_date(first[t][b])}。",
        f"图中，两个人第一次使用同一个词，最多相隔 {gaps[t]:,} 个月。",
    )


def _renumber(plate, n):
    if plate is None:
        return None
    svg = re.sub(
        r"(<text [^>]*>)\d{2}(</text>)", lambda m: f"{m[1]}{n:02d}{m[2]}", plate.svg, count=1
    )
    return Plate(
        f"{n:02d}-" + plate.key.split("-", 1)[1],
        svg,
        plate.title,
        plate.value,
        plate.body,
        plate.note,
    )


def _fallback(data, names, stable):
    return [
        Plate(k, v, *desc, side)
        for (k, v), desc, side in zip(
            figures(data, names, stable=stable).items(), captions(data, names), observations(data)
        )
    ]


def select_plates(data, messages, book, *, stable=None):
    """Keep built-in statistics usable for single-author, clipped and sparse inputs."""
    names = {p: book.notes.aliases[p] for p in sorted(data["people"], key=lambda p: int(p[1:]))}
    old = _fallback(data, names, stable)
    plates = [old[0], old[1]]
    twin = len(names) == 2 and book.mode != "group"
    shown = set(sorted(names, key=lambda k: -data["people"][k]["messages"])[:8])
    matrix = old[7] if any(e["from"] in shown and e["to"] in shown for e in data["edges"]) else None
    words = _words(data, names, book)
    if book.mode == "group":
        shared = _day_pairs(data, names)
        plates.extend(
            [
                _busy(messages),
                old[4],
                matrix or old[3],
                shared or old[5],
                old[2],
                old[5] if shared else old[6],
                words or _lengths(messages),
            ]
        )
    elif twin:
        ends = _two_circles(data, names)
        speed = _switches(messages, names)
        if book.mode == "couple":
            plates.extend(
                [
                    _late(messages),
                    ends,
                    matrix or old[3],
                    _voices(messages, names),
                    speed or old[5],
                    _smiles(messages, names)
                    or _timeline(data, names, book)
                    or _balance(data, names)
                    or (old[3] if matrix else old[5] if speed else old[2]),
                ]
            )
        else:
            ret = _returns(data, names)
            plates.extend(
                [
                    ret or old[3],
                    ends,
                    old[5],
                    _balance(data, names) or _voices(messages, names),
                    speed or old[2],
                    _timeline(data, names, book)
                    or matrix
                    or _smiles(messages, names)
                    or (old[3] if ret else _late(messages)),
                ]
            )
        plates.append(words or _lengths(messages))
    else:
        plates.extend(
            [
                old[2],
                old[3],
                old[4],
                old[5],
                _late(messages),
                matrix or _busy(messages),
                words or _lengths(messages),
            ]
        )
    return [_renumber(p, i) for i, p in enumerate(plates, 1)]
