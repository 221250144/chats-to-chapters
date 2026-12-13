"""Reproduce the figures and numeric claims used by the README, using synthetic data only."""

from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from chat_yearbook import export, load, load_config
from examples.discover import discover
from examples.extension import pair_by_year

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "chat_yearbook" / "samples"
CHECKS = {"duo": (53, 14, "05-first-last"), "group": (60, 31, "08-quotes")}


def check(condition, detail):
    if not condition:
        raise SystemExit(f"Mismatch: {detail}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--update", action="store_true", help="rewrite only the two reviewed README figures"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        for name, (messages, quotes, chart) in CHECKS.items():
            output = Path(tmp) / name
            tx = load(SAMPLES / f"{name}.jsonl")
            cfg = load_config(SAMPLES / f"{name}.json")
            export(tx, output, config=cfg, include_quotes=True)
            metrics = json.loads((output / "metrics.json").read_text(encoding="utf-8"))
            s = metrics["summary"]
            check((s["messages"], s["quotes"]) == (messages, quotes), name)
            check(len(list((output / "figures").glob("*.svg"))) == 9, name + " figure count")
            if name == "group":
                paragraphs = discover(tx)[0]["years"]
                check(
                    [a["start"] for a in paragraphs.values()] == [15, 28, 53],
                    "group passage selection",
                )
                rows = list(pair_by_year(metrics, "P2", "P3"))
                check(
                    [(r["year"], r["P2→P3"], r["P3→P2"]) for r in rows]
                    == [("2023", 0, 3), ("2024", 2, 1), ("2025", 3, 1)],
                    "group annual pair counts",
                )
            else:
                check(
                    (metrics["people"]["P1"]["first"], metrics["people"]["P2"]["last"]) == (8, 9),
                    "duo",
                )
            generated = (output / "figures" / f"{chart}.svg").read_bytes()
            path = ROOT / "docs" / "figures" / f"{name}.svg"
            if args.update:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(generated)
            check(path.is_file() and generated == path.read_bytes(), f"docs/figures/{name}.svg")
            print(f"{name}: {messages} messages, {quotes} quotes, 9 figures OK")


if __name__ == "__main__":
    main()
