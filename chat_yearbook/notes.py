"""A reading is authored by the analyst. Every citation refers to a real source position."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .analysis import _terms
from .model import InputError, Transcript


@dataclass(frozen=True)
class Reading:
    title: str
    body: str
    lines: tuple[int, ...]


@dataclass(frozen=True)
class Notes:
    title: str
    aliases: dict[str, str]
    terms: tuple[str, ...] = ()
    readings: tuple[Reading, ...] = ()
    source_sha256: str = field(default="", repr=False)


def draft(transcript: Transcript):
    """Make a local template. No user IDs, nicknames or message text."""
    return {
        "source_sha256": transcript.digest,
        "title": "双人对话" if transcript.kind == "duo" else "群聊记录",
        "aliases": {m.who: m.who for m in transcript.messages},
        "terms": [],
        "readings": [],
    }


def _string(value, width):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > width
        or not value.isprintable()
    ):
        raise InputError(f"标题、别名和解读须为单行非空文本，当前字段上限 {width} 字符。")
    return value


def validate(transcript: Transcript, config: dict, *, since="", until="", _limit=12) -> Notes:
    base = draft(transcript)
    if not isinstance(config, dict) or set(config) - set(base):
        raise InputError("解读配置有未知字段或结构不符。")
    if config.get("source_sha256") != transcript.digest:
        raise InputError("配置与当前记录不匹配。请重新生成草稿并核对引文。")
    title = _string(config.get("title", base["title"]), 80)
    aliases = config.get("aliases", {})
    if not isinstance(aliases, dict) or not aliases.keys() <= base["aliases"].keys():
        raise InputError("别名需要使用当前记录的 P 编号。")
    people = {**base["aliases"], **{p: _string(a, 24) for p, a in aliases.items()}}
    if len({v.strip().casefold() for v in people.values()}) != len(people):
        raise InputError("不同发言人的别名不能相同。")
    terms = config.get("terms", [])
    if not isinstance(terms, list):
        raise InputError("terms 需要一个数组。")
    _terms(terms)
    readings = config.get("readings", [])
    if not isinstance(readings, list):
        raise InputError("readings 需要一个数组。")
    items = transcript.select(since, until)
    first, last = items[0].pos, items[-1].pos
    result = []
    for i, reading in enumerate(readings, 1):
        if not isinstance(reading, dict) or set(reading) != {"title", "body", "lines"}:
            raise InputError(f"第 {i} 段解读须有 title、body、lines。")
        lines = reading["lines"]
        if (
            not isinstance(lines, list)
            or not 1 <= len(lines) <= _limit
            or any(type(v) is not int or not first <= v <= last for v in lines)
        ):
            raise InputError(f"第 {i} 段需引用 1 至 {_limit} 个所选日期内的消息编号。")
        if lines != sorted(set(lines)):
            raise InputError(f"第 {i} 段的引文编号需递增、无重复。")
        result.append(
            Reading(_string(reading["title"], 80), _string(reading["body"], 2000), tuple(lines))
        )
    return Notes(title, people, tuple(terms), tuple(result), transcript.digest)


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise InputError("配置中存在重复键。")
    return dict(pairs)


def load_config(path) -> dict:
    try:
        config = json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)
    except InputError:
        raise
    except (ValueError, RecursionError):
        raise InputError("配置文件需要有效的 UTF-8 JSON。") from None
    if not isinstance(config, dict):
        raise InputError("配置需要一个 JSON 对象。")
    return config
