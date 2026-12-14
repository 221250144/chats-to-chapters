"""Prepare small, content-free leads and page through passages on demand."""

from __future__ import annotations

import json
import tempfile
from bisect import bisect_right
from collections import Counter
from pathlib import Path

from .analysis import _matches, analyze
from .discovery import callbacks, discover
from .manuscript import edition_draft
from .model import InputError
from .report import _publish
from .scenes import chunks


def _trail(messages):
    """Repeated short lines across dates, longest gaps and dated explicit replies.

    Candidate text is used only in memory. Leads contain positions, dates and counts.
    Bound stored occurrences per key and never emit tokens, hashes or source IDs.
    """
    repeats = {}
    links = []
    gaps = []
    last = None
    start = messages[0].pos
    for m in messages:
        if last and (m.at.date() - last.at.date()).days > 1:
            gaps.append(
                {
                    "before": last.pos,
                    "after": m.pos,
                    "empty_days": (m.at.date() - last.at.date()).days - 1,
                }
            )
        if m.target and m.target >= start:
            target = messages[m.target - start]
            if target.who != m.who and target.at.date() != m.at.date():
                links.append(
                    {
                        "before": target.pos,
                        "after": m.pos,
                        "days": (m.at.date() - target.at.date()).days,
                    }
                )
        text = m.text.strip().casefold()
        if 0 < len(text) <= 60:
            if text not in repeats:
                repeats[text] = [m, m, None, 1]
            else:
                row = repeats[text]
                row[1] = m
                row[3] += 1
                if m.who != row[0].who and row[2] is None:
                    row[2] = m
        last = m

    def rank(item):
        text, (first, last, other, count) = item
        return (
            other is not None,
            first.at.year != last.at.year,
            len(text) >= 3,
            min(len(text), 20),
            (last.at - first.at).days,
            -count,
        )

    recurring = []
    for _, (first, last, other, count) in sorted(
        ((k, v) for k, v in repeats.items() if v[0].at.date() < v[1].at.date()),
        key=rank,
        reverse=True,
    )[:24]:
        recurring.append(
            {
                "first": first.pos,
                "another_speaker": other.pos if other else None,
                "last": last.pos,
                "count": count,
            }
        )
    return {
        "repeated_lines": recurring,
        "returns": sorted(gaps, key=lambda x: -x["empty_days"])[:12],
        "later_replies": sorted(links, key=lambda x: -x["days"])[:12],
    }


def _duets(data, parts):
    """Find pair entrances, including people without any attributed replies."""
    from collections import defaultdict
    from itertools import combinations

    all_people = data["people"]
    # Avoid an unbounded quadratic expansion on a large public room.
    focus = sorted(all_people, key=lambda p: (-all_people[p]["messages"], int(p[1:])))[:16]
    watched = set(focus)
    samples = {}
    counts = Counter()
    directions = {(e["from"], e["to"]): e["quotes"] for e in data["edges"]}
    years = defaultdict(dict)
    for part in parts:
        who = sorted(watched.intersection(m.who for m in part), key=lambda p: int(p[1:]))
        if len(who) < 2:
            continue
        for pair in combinations(who, 2):
            counts[pair] += 1
            score = (len(who), -len(part))
            if pair not in samples or score < samples[pair][0]:
                samples[pair] = (score, part[0].pos)
            years[pair].setdefault(str(part[0].at.year), part[0].pos)
    result = []
    for a, b in combinations(sorted(focus, key=lambda p: int(p[1:])), 2):
        result.append(
            {
                "people": [a, b],
                "together": counts[a, b],
                "entry": samples.get((a, b), (0, None))[1],
                "first_by_year": years[a, b],
                "a_quotes_b": directions.get((a, b), 0),
                "b_quotes_a": directions.get((b, a), 0),
            }
        )
    return result


def _monthly(tx, messages, *, start=None):
    """A bounded reading list per month. Prefer several dates over one long burst."""
    first_pos = messages[0].pos if start is None else start
    result = {}
    for part in chunks(messages):
        people = {m.who for m in part}
        turns = sum(a.who != b.who for a, b in zip(part, part[1:]))
        targets = [
            m.target
            for m in part
            if m.target and m.target >= first_pos and tx.messages[m.target - 1].who != m.who
        ]
        if not turns and not targets:
            continue
        day = part[0].day
        exchange = sum(
            a.who != b.who and a.who == c.who for a, b, c in zip(part, part[1:], part[2:])
        )
        row = {
            "start": part[0].pos,
            "end": part[-1].pos,
            "day": day,
            "people": len(people),
            "turns": turns,
            "links": len(targets),
            "back_and_forth": exchange,
            "earlier": min(targets) if targets else None,
        }
        result.setdefault(day[:7], []).append(row)
    return {month: _pick_month(tx, rows) for month, rows in result.items()}


def _pick_month(tx, candidates):
    # Candidates are time ordered. A typical date gets equal weight even
    # when another day contains hundreds of consecutive chunks.
    days = sorted({r["day"] for r in candidates})
    middle = days[(len(days) - 1) // 2]
    typical = sorted(r["end"] - r["start"] for r in candidates)[(len(candidates) - 1) // 2]
    picks = {}
    used = set()

    def take(label, pool, score):
        if not pool:
            return
        best = max(pool, key=lambda r: (r["day"] not in used, score(r)))
        picks[label] = best
        used.add(best["day"])
        candidates.remove(best)

    take(
        "revisit",
        [r for r in candidates if r["earlier"] and tx.messages[r["earlier"] - 1].day < r["day"]],
        lambda r: (r["start"] - r["earlier"], r["links"]),
    )
    take(
        "turns",
        [r for r in candidates if r["turns"]],
        lambda r: (r["turns"], r["back_and_forth"], r["links"]),
    )
    take("most_links", [r for r in candidates if r["links"]], lambda r: (r["links"], r["turns"]))
    take(
        "together",
        [r for r in candidates if r["people"] > 2],
        lambda r: (r["people"], r["turns"]),
    )
    take(
        "typical",
        candidates,
        lambda r: (r["day"] == middle, -abs(r["end"] - r["start"] - typical), r["turns"]),
    )
    take(
        "quiet",
        [r for r in candidates if 3 <= r["end"] - r["start"] + 1 <= 9],
        lambda r: (r["back_and_forth"], r["turns"]),
    )
    return picks


def leads(tx, *, since="", until="", clusters=4, model_dir=None):
    """Mix peak, typical and quieter slices with per-speaker and explicit quote candidates."""
    messages = tx.select(since, until)
    data = analyze(tx, since=since, until=until)
    yearly = {}
    candidates = {}
    pair_edges = {}
    people = {}
    chunks_count = 0
    entries = {}
    for part in chunks(messages):
        chunks_count += 1
        first, last = part[0], part[-1]
        year = first.day[:4]
        count = Counter(m.who for m in part)
        links = []
        for m in part:
            if m.target is not None and m.target >= messages[0].pos:
                other = tx.messages[m.target - 1].who
                if other != m.who:
                    pair_edges.setdefault((m.who, other), [m.pos, m.target])
                    links.append([m.pos, m.target])
        summary = {
            "day": first.day,
            "start": first.pos,
            "end": last.pos,
            "messages": len(part),
            "speakers": list(count),
            "links": len(links),
        }
        yearly.setdefault(year, []).append(summary)
        for p, n in count.items():
            entries.setdefault(p, {}).setdefault(year, [first.pos, last.pos])[1] = last.pos
            key = (len(count) > 1, bool(links), n, len(part))
            if p not in people or key > people[p][0]:
                people[p] = (key, first.pos)
    for year, rows in yearly.items():
        ordered = sorted(rows, key=lambda r: r["messages"])
        typical = ordered[(len(rows) - 1) // 2]
        candidates[year] = {
            "passages": len(rows),
            "first": rows[0],
            "typical": typical,
            "busiest": ordered[-1],
            "most_links": max(rows, key=lambda r: r["links"])
            if any(r["links"] for r in rows)
            else None,
            "last": rows[-1],
        }
    speakers = {
        p: {"passage": people[p][1], "year_bounds": entries[p], **stats}
        for p, stats in data["people"].items()
    }
    edges = [{**e, "example": pair_edges[e["from"], e["to"]]} for e in data["edges"]]
    groups = (
        discover(tx, k=clusters, model_dir=model_dir, since=since, until=until) if clusters else []
    )
    return {
        "summary": data["summary"],
        "period": data["period"],
        "passages": chunks_count,
        "timeline": candidates,
        "months": _monthly(tx, messages),
        "years": data["years"],
        "speakers": speakers,
        "directions": edges,
        "clusters": groups,
        "callbacks": callbacks(messages),
        "trails": _trail(messages),
        "duets": _duets(data, chunks(messages)) if tx.kind == "group" else [],
    }


def prepare(tx, output, *, mode=None, since="", until="", clusters=4, model_dir=None):
    if type(clusters) is not int or not 0 <= clusters <= 30 or (not clusters and model_dir):
        raise InputError("分组数应为 0 至 30，模型检索需要启用分组。")
    config = edition_draft(tx, mode=mode, since=since, until=until)
    index = leads(tx, since=since, until=until, clusters=clusters, model_dir=model_dir)
    path = Path(output)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as root:
        staging = Path(root) / "work"
        staging.mkdir(mode=0o700)
        for name, obj in (("leads", index), ("book", config)):
            (staging / f"{name}.json").write_bytes(
                (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode()
            )
        _publish(staging, path)
    return {
        "mode": config["mode"],
        "messages": index["summary"]["messages"],
        "passages": index["passages"],
        "months_with_candidates": len(index["months"]),
        "years": list(index["years"]),
        "clusters": len(index["clusters"]),
        "callbacks": len(index["callbacks"]),
        "people": len(index["speakers"]),
    }


def passages(
    tx,
    *,
    since="",
    until="",
    after=0,
    limit=5,
    person=None,
    show_text=False,
    positions=None,
    book=None,
    track=None,
    highlights=None,
    context=False,
    spread=False,
    exclude=(),
):
    """A cursor over complete chunks. Limit input size even for huge archives."""
    if type(limit) is not int or type(after) is not int or not 1 <= limit <= 30 or after < 0:
        raise InputError("批量大小为 1 至 30，游标须为非负整数。")
    if book is not None:
        if book.notes.source_sha256 != tx.digest:
            raise InputError("配置与当前记录不匹配。")
        if since or until:
            raise InputError("使用书稿时请在书稿中设置日期范围。")
        since, until = book.since, book.until
    items = tx.select(since, until)
    if sum(x is not None for x in (track, highlights, positions)) > 1:
        raise InputError("选词追踪、按年选读和按位置回读只能选一种。")
    if type(context) is not bool or (context and positions is None):
        raise InputError("--context 只用于按编号回读相邻片段。")
    if track is not None:
        if book is None or type(track) is not int or not 1 <= track <= len(book.notes.terms):
            raise InputError("--track 需要 --config 和 terms 中从 1 开始的有效序号。")
        word = book.notes.terms[track - 1]
        pattern = word.casefold()
        exact = word in book.exact_terms
        excluded = book.term_exclusions.get(word, ())
    if spread and (highlights is None or after):
        raise InputError("--spread 只用于 --highlights 取样，不与翻页游标合用。")
    if highlights is not None:
        if (
            person
            or not isinstance(highlights, str)
            or len(highlights) != 4
            or not any(m.day[:4] == highlights for m in items)
        ):
            raise InputError("--highlights 需指定本范围内有记录的四位年份，不能叠加成员过滤。")
        filtered = tuple(m for m in items if m.day[:4] == highlights)
        # Keep valid prior-year reply targets from the full scope of the book.
        months = _monthly(tx, filtered, start=items[0].pos)
        options = [
            [r["start"] for r in picks.values() if r["start"] not in exclude]
            for picks in months.values()
        ]
        options = [m for m in options if m]
        if spread:
            # Sample endpoints and evenly distributed eligible months, not just January.
            n = min(limit, len(options))
            indices = (
                [len(options) // 2]
                if n == 1
                else [round(i * (len(options) - 1) / (n - 1)) for i in range(n)]
            )
            wanted = {options[i][0] for i in indices}
        else:
            wanted = {v for month in options for v in month}
    if after > items[-1].pos or (person and not any(m.who == person for m in items)):
        raise InputError("游标或成员不在此范围内。")
    if positions is not None:
        if (
            after
            or person
            or not 1 <= len(positions) <= 30
            or any(
                type(pos) is not int or not items[0].pos <= pos <= items[-1].pos
                for pos in positions
            )
        ):
            raise InputError("--positions 需要范围内的 1 至 30 个编号，不能与游标或成员过滤混用。")
        selected = set(positions)
        limit = 30
        if context:
            if len(selected) > 10:
                raise InputError("含前后文时最多选 10 个位置。")
            bounds = [p[0].pos for p in chunks(items)]
            starts = {bisect_right(bounds, k) - 1 for k in selected}
            expanded = {
                bounds[j] for k in starts for j in (k - 1, k, k + 1) if 0 <= j < len(bounds)
            }
    result = []
    next_cursor = None
    for part in chunks(items):
        if part[0].pos in exclude:
            continue
        if positions is not None:
            if context and part[0].pos not in expanded:
                continue
            if not context and not any(m.pos in selected for m in part):
                continue
        if part[-1].pos <= after or (person and not any(m.who == person for m in part)):
            continue
        if highlights is not None and part[0].pos not in wanted:
            continue
        if track is not None:
            hits = [
                m.pos
                for m in part
                if (not person or person == m.who)
                and _matches(m.text.casefold(), pattern, exact, excluded)
            ]
            if not hits:
                continue
        if len(result) == limit:
            next_cursor = result[-1]["end"]
            break
        lines = []
        for m in part:
            line = {"pos": m.pos, "who": m.who, "time": m.at.isoformat()}
            if m.target and m.target >= items[0].pos:
                line["target"] = m.target
            if show_text:
                line["text"] = m.text
            lines.append(line)
        item = {"start": part[0].pos, "end": part[-1].pos, "lines": lines}
        if track is not None:
            item["matches"] = hits
        result.append(item)
    response = {"passages": result, "next_after": next_cursor}
    if highlights is not None:
        response["selection"] = {
            "spread": spread,
            "eligible_months": len(options),
            "returned_months": sorted({p["lines"][0]["time"][:7] for p in result}),
            "eligible_passages": sum(map(len, options)),
        }
    if positions is not None:
        ordered = sorted(selected)
        response["intervals"] = [
            {
                "before": a,
                "after": b,
                "seconds": (tx.messages[b - 1].at - tx.messages[a - 1].at).total_seconds(),
                "calendar_days": (tx.messages[b - 1].at.date() - tx.messages[a - 1].at.date()).days,
            }
            for a, b in zip(ordered, ordered[1:])
        ]
    return response
