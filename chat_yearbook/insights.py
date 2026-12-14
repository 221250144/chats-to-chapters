"""Short factual observations for captions. Interpretations come only from the manuscript."""

from __future__ import annotations

from .figures import short

DAY_NAMES = "一二三四五六日"


def captions(data, names):
    summary = data["summary"]
    people = data["people"]
    days = data["days"]
    years = data["years"]

    def display(person):
        return short(names[person], 10)

    peak = max(days, key=lambda k: days[k]["messages"])
    month = max(data["months"], key=lambda k: data["months"][k]["messages"])
    hour = data["hours"].index(max(data["hours"]))
    weekday = data["weekdays"].index(max(data["weekdays"]))
    h = data["hours"][hour]
    w = data["weekdays"][weekday]

    def leaders(field, label):
        top = max(v[field] for v in people.values())
        names = [display(p) for p, v in people.items() if v[field] == top]
        if len(names) == 1:
            return f"{names[0]} {label} {top:,} 次"
        if len(names) == 2:
            return f"{'、'.join(names)} 各{label} {top:,} 次"
        return f"有 {len(names):,} 人并列，各{label} {top:,} 次"

    top_month = data["months"][month]["messages"]
    month_count = sum(v["messages"] == top_month for v in data["months"].values())
    month_text = (
        f"{month.replace('-', '.')} 最多，有 {top_month:,} 条"
        if month_count == 1
        else f"有 {month_count} 个月并列最多，各有 {top_month:,} 条"
    )
    top_weeks = [DAY_NAMES[i] for i, v in enumerate(data["weekdays"]) if v == w]
    week_caption = f"星期{top_weeks[0]}" if len(top_weeks) == 1 else f"{len(top_weeks)} 天并列"
    week_text = "、".join("周" + v for v in top_weeks) + ("各" if len(top_weeks) > 1 else "共")
    streak = summary["longest_streak"]
    run = (
        f"最长连续聊了 {streak:,} 天。"
        if streak > 1
        else f"这段记录有 {len(days):,} 个日期留下文字。"
    )
    gaps = [p for p in people if people[p]["median_gap_seconds"] is not None]
    edges = data["edges"]

    if gaps:
        scale, unit = (60, "分钟") if data.get("time_precision") == "minute" else (1, "秒")
        gap_text = "，".join(
            f"{display(p)} {people[p]['median_gap_seconds'] / scale:g} {unit}"
            for p in sorted(gaps, key=lambda p: -people[p]["switches"])[:2]
        )
        gap_body = f"同一段里换人接话，{gap_text}。这里取的是各自的中位数。"
        if scale == 60:
            gap_body += "同一分钟内的两句，记录的间隔为零。"
    else:
        gap_body = "这段时间里，没有两个人在同一段对话里接连发言。"
    if edges:
        edge = edges[0]
        a, b = edge["from"], edge["to"]
        back = next((e["quotes"] for e in edges if e["from"] == b and e["to"] == a), 0)
        edge_body = f"{display(a)} 引用了 {display(b)} 的话 {edge['quotes']:,} 次。反过来，{display(b)} 引用 {display(a)} 共 {back:,} 次。"
    else:
        edge_body = "这份记录里没有能对应到另一位发言人原句的引用。"
    echoes = sum(v["echoes"] for v in people.values())
    motif_body = f"有 {echoes:,} 次，上一句刚说完，换了个人又说了一遍。"
    motif_record = f"{echoes:,} 次"
    if data["terms"]:
        hits = [
            (sum(sum(b["terms"].get(term, {}).values()) for b in years.values()), term)
            for term in data["terms"][:6]
        ]
        n, term = max(hits, key=lambda v: v[0])
        motif_body = f"有 {n:,} 条文字提到了「{short(term, 12)}」，分布在 {sum(term in v['terms'] for v in data['months'].values()):,} 个有记录的月份里。"
        motif_record = f"{n:,} 条"
    return [
        (
            "日历上有光的格子",
            f"{summary['days']:,} 天",
            f"{peak.replace('-', '.')} 留下 {days[peak]['messages']:,} 条文字。{run}",
        ),
        (
            "把日子一页页翻过",
            f"{summary['messages']:,} 条",
            f"一共 {len(data['months']):,} 个月有记录，{month_text}。",
        ),
        (
            "一天里的相逢",
            f"{hour:02d}:00",
            f"从 {hour:02d}:00 到 {hour:02d}:59，一共留下 {h:,} 条文字，占这段时间所有消息的 {h / summary['messages']:.1%}。",
        ),
        (
            "星期几最热闹",
            week_caption,
            f"{week_text}有 {w:,} 条文字。周六和周日合计 {sum(data['weekdays'][5:]):,} 条。",
        ),
        (
            "开头一句，收尾一句",
            f"{summary['shared_days']:,} 天",
            f"有 {summary['shared_days']:,} 天有多人发言。{leaders('first', '开头')}，{leaders('last', '收尾')}。",
        ),
        (
            "下一段从谁开始",
            f"{summary['sessions']:,} 段",
            f"跨日或停下半小时后重新开口，算新的一段。{leaders('starts', '开场')}。",
        ),
        ("两句话之间", f"{sum(v['switches'] for v in people.values()):,} 次", gap_body),
        ("接住哪一句", f"{summary['quotes']:,} 次", edge_body),
        ("那些熟悉的字眼" if data["terms"] else "再说一遍", motif_record, motif_body),
    ]


def observations(data):
    """A second, unrelated detail on each plate, without disclosing message text."""
    summary = data["summary"]
    days = data["days"]
    people = data["people"]
    edges = data["edges"]
    yearly = data["years"]
    authors = [set(info["by"]) for info in yearly.values()]
    present = len(set.intersection(*authors))
    mixed = sum(day["first"] != day["last"] for day in days.values())
    largest = max(day["messages"] for day in days.values())
    high_days = sum(day["messages"] == largest for day in days.values())
    openers = sum(bool(person["starts"]) for person in people.values())
    links = {(e["from"], e["to"]) for e in edges}
    mutual = sum((b, a) in links for a, b in links) // 2
    dated = len(days)
    morning = sum(data["hours"][:6])
    late = sum(data["hours"][22:])
    weekend = sum(data["weekdays"][5:])
    top_day = max(days, key=lambda d: days[d]["messages"])
    intro = (
        f"消息最多的那天，有 {len(days[top_day]['by']):,} 人发过言。"
        if high_days == 1
        else f"有 {high_days:,} 天并列最多，每天各有 {largest:,} 条文字。"
    )
    most = max(yearly, key=lambda y: yearly[y]["messages"])
    span = (
        f"{present:,} 人在每个有记录的年份都说过话。"
        if len(yearly) > 1
        else f"{most} 年有 {len(data['months']):,} 个月留下了文字。"
    )
    gaps = sum(info["switches"] for info in people.values())
    neighbors = summary["messages"] - summary["sessions"]
    turn = (
        f"同段的 {neighbors:,} 对相邻消息里，有 {neighbors - gaps:,} 对是同一个人连着说的。"
        if neighbors
        else "有记录的每段对话都只有一条文字。"
    )
    if data["terms"]:
        terms = data["terms"][:6]
        shared = sum(
            sum(sum(bucket["terms"].get(t, {}).values()) > 0 for bucket in yearly.values())
            == len(yearly)
            for t in terms
        )
        last = f"图里选了 {len(terms)} 个词，其中 {shared} 个出现在每个有记录的年份。"
    else:
        repeated = sum(bool(p["echoes"]) for p in people.values())
        last = f"有 {repeated:,} 位发言人紧接着别人说过相同的话。"
    return [
        intro,
        span,
        f"晚上十点到午夜有 {late:,} 条，零点到清晨六点前有 {morning:,} 条。",
        f"周末的文字占 {weekend / summary['messages']:.1%}，周一到周五合计 {summary['messages'] - weekend:,} 条。",
        f"在 {dated:,} 个有记录的日子里，有 {mixed:,} 天由不同的人开头和收尾。",
        f"有 {openers:,} 人开过场，平均每个有记录的日子聊 {summary['sessions'] / dated:.1f} 段。",
        turn,
        f"有 {mutual:,} 对发言人彼此都引用过对方。"
        if links
        else "相邻发言里可能有接话，导出文件没有留下可核对的跨人引用。",
        last,
    ]
