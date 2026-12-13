"""Explore recurring multi-speaker passages before choosing search terms."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from chat_yearbook import InputError, load
from chat_yearbook.discovery import discover

SAMPLE = Path(__file__).resolve().parents[1] / "chat_yearbook" / "samples" / "group.jsonl"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path, default=SAMPLE)
    parser.add_argument("--clusters", type=int, default=3)
    parser.add_argument("--model-dir", type=Path)
    args = parser.parse_args()
    try:
        result = discover(load(args.file), k=args.clusters, model_dir=args.model_dir)
    except InputError as e:
        parser.error(str(e))
    except OSError:
        parser.error("无法读取输入文件。")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
