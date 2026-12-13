"""Run from checkout with python -m examples.extension. No edits to the core."""

from __future__ import annotations

import json
from pathlib import Path

from chat_yearbook import InputError, Record, analyze, load, normalize, parse_time

SAMPLE = Path(__file__).resolve().parents[1] / "chat_yearbook" / "samples" / "group.jsonl"


def read_pipe(lines):
    """Example only. Each line has time|author|message ID|replied-to ID|direct text."""
    for line in lines:
        fields = line.rstrip("\r\n").split("|", 4)
        if len(fields) != 5:
            raise InputError("示例格式需要五个字段。")
        time, author, key, reply, text = fields
        yield Record(parse_time(time), author, text, key, reply)


def pair_by_year(metrics, a, b):
    """Compare two directions. Works on metrics.json alone. Direction is quoter → original."""
    if a == b or not {a, b} <= set(metrics["people"]):
        raise InputError("需要两个不同的发言人。")
    lookup = {(e["from"], e["to"]): e["years"] for e in metrics["edges"]}
    for year, bucket in metrics["years"].items():
        a_b = lookup.get((a, b), {}).get(year, 0)
        b_a = lookup.get((b, a), {}).get(year, 0)
        yield {
            "year": year,
            f"{a}→{b}": a_b,
            f"{b}→{a}": b_a,
            "both_spoke": a in bucket["by"] and b in bucket["by"],
            "pair_share_of_all_quotes": round((a_b + b_a) / bucket["quotes"], 4)
            if bucket["quotes"]
            else None,
        }


def main():
    private = normalize(
        read_pipe(
            [
                "2024-05-10T07:00|sun|s1||书还够吗",
                "2024-05-10T07:04|moon|m1|s1|还剩三本",
            ]
        )
    )
    stats = analyze(load(SAMPLE))
    print(
        json.dumps(
            {
                "custom_reader": analyze(private)["summary"],
                "pair_by_year": list(pair_by_year(stats, "P2", "P3")),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
