"""Prepare small, content-free leads and page through passages on demand."""

from __future__ import annotations

import json
import tempfile
from collections import Counter
from pathlib import Path

from .analysis import analyze
from .discovery import discover
from .manuscript import edition_draft
from .model import InputError
from .report import _publish
from .scenes import chunks


def leads(tx, *, since="", until="", clusters=4, model_dir=None):
    """Mix peak, typical and quieter slices with per-speaker and explicit quote candidates."""
    messages = tx.select(since, until)
    data = analyze(tx, since=since, until=until)
    yearly = {}
    candidates = {}
    pair_edges = {}
    people = {}
    chunks_count = 0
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
    speakers = {p: {"passage": people[p][1], **stats} for p, stats in data["people"].items()}
    edges = [{**e, "example": pair_edges[e["from"], e["to"]]} for e in data["edges"]]
    groups = (
        discover(tx, k=clusters, model_dir=model_dir, since=since, until=until) if clusters else []
    )
    return {
        "summary": data["summary"],
        "period": data["period"],
        "passages": chunks_count,
        "timeline": candidates,
        "years": data["years"],
        "speakers": speakers,
        "directions": edges,
        "clusters": groups,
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
        "years": list(index["years"]),
        "clusters": len(index["clusters"]),
        "people": len(index["speakers"]),
    }


def passages(tx, *, since="", until="", after=0, limit=5, person=None, show_text=False):
    """A cursor over complete chunks. Limit input size even for huge archives."""
    if type(limit) is not int or type(after) is not int or not 1 <= limit <= 30 or after < 0:
        raise InputError("批量大小为 1 至 30，游标须为非负整数。")
    items = tx.select(since, until)
    if after > items[-1].pos or (person and not any(m.who == person for m in items)):
        raise InputError("游标或成员不在此范围内。")
    result = []
    next_cursor = None
    for part in chunks(items):
        if part[-1].pos <= after or (person and not any(m.who == person for m in part)):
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
        result.append({"start": part[0].pos, "end": part[-1].pos, "lines": lines})
    return {"passages": result, "next_after": next_cursor}
