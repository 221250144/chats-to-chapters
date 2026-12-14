"""Normalized inputs and in-memory messages shared by analysis and excerpt rendering."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Optional

CN = timezone(timedelta(hours=8))


class InputError(ValueError):
    """A user-visible input problem. Never include message text or platform IDs."""


@dataclass(frozen=True)
class Record:
    """One adapter's direct text. Strings identify a sender within a conversation."""

    at: datetime
    sender: str = field(repr=False)
    text: str = field(repr=False)
    key: str = field(default="", repr=False)
    reply: str = field(default="", repr=False)
    sender_check: str = field(default="", repr=False)
    reply_check: str = field(default="", repr=False)
    room: str = field(default="", repr=False)
    kind: str = ""


@dataclass(frozen=True)
class Message:
    """1-based positions in a stable, time-sorted, deduplicated transcript."""

    pos: int
    at: datetime
    who: str
    text: str = field(repr=False)
    target: Optional[int] = None
    minute_precision: bool = False

    @property
    def day(self) -> str:
        return self.at.date().isoformat()

    @property
    def iso_time(self) -> str:
        return self.at.isoformat(timespec="minutes" if self.minute_precision else "auto")

    @property
    def clock(self) -> str:
        return self.at.strftime("%H:%M" if self.minute_precision else "%H:%M:%S")


@dataclass(frozen=True)
class Transcript:
    messages: tuple[Message, ...] = field(repr=False)
    kind: str
    digest: str = field(repr=False)
    skipped: int = 0
    duplicates: int = 0
    unmatched: int = 0

    def select(self, since: str = "", until: str = "") -> tuple[Message, ...]:
        for value in (since, until):
            try:
                if value and date.fromisoformat(value).isoformat() != value:
                    raise ValueError
            except (TypeError, ValueError):
                raise InputError("日期需为 YYYY-MM-DD。") from None
        if since and until and since > until:
            raise InputError("日期范围顺序错误。")
        if not (since or until):
            return self.messages
        selected = tuple(
            m
            for m in self.messages
            if (not since or m.day >= since) and (not until or m.day <= until)
        )
        if not selected:
            raise InputError("该时段没有有效文字。")
        return selected


def normalize(
    records: Iterable[Optional[Record]], *, zone: timezone = CN, minute_precision: bool = False
) -> Transcript:
    """Normalize a single conversation. None denotes a deliberately skipped record."""
    skipped = duplicates = unmatched = 0
    items = []
    seen = {}
    scope = None
    kind = ""
    for i, r in enumerate(records, 1):
        if r is None:
            skipped += 1
            continue
        if (
            not isinstance(r, Record)
            or not isinstance(r.text, str)
            or not all(
                isinstance(x, str)
                for x in (r.sender, r.key, r.reply, r.room, r.sender_check, r.reply_check, r.kind)
            )
        ):
            raise InputError(f"记录 {i} 的字段类型无效。")
        if scope is not None and scope != (r.room, r.kind):
            raise InputError(f"记录 {i} 属于另一个会话或类型。请先拆分文件。")
        scope = (r.room, r.kind)
        kind = r.kind
        if kind not in ("", "duo", "group"):
            raise InputError("未知的会话类型。")
        if not r.text.strip():
            skipped += 1
            continue
        if not r.sender.strip() or not isinstance(r.at, datetime) or r.at.utcoffset() is None:
            raise InputError(f"记录 {i} 缺少稳定的作者标识或带时区的时间。")
        if r.key and r.key in seen:
            if seen[r.key] != r:
                raise InputError(f"记录 {i} 的消息 ID 与其他内容冲突。")
            duplicates += 1
            continue
        if r.key:
            seen[r.key] = r
        items.append(r)
    if not items:
        raise InputError("没有可用的直接文字。")
    seen.clear()
    items.sort(key=lambda r: r.at)
    people = {}
    originals = {}
    messages = []
    digest = hashlib.sha256()
    if minute_precision:
        digest.update(b"minute-precision\n")
    for pos, r in enumerate(items, 1):
        who = people.setdefault(r.sender, f"P{len(people) + 1}")
        at = r.at.astimezone(zone)
        target = None
        if r.reply:
            match = originals.get(r.reply)
            if match and (not r.reply_check or match[1] == r.reply_check):
                target = match[0]
            else:
                unmatched += 1
        if r.key:
            originals[r.key] = (pos, r.sender_check)
        messages.append(Message(pos, at, who, r.text, target, minute_precision))
        # An edit, a changed participant or a re-ordered tie invalidates positional notes.
        values = [r.room, r.kind, at.isoformat(), r.sender, r.key, r.reply, r.text, target]
        digest.update(
            json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
        )
    if kind == "duo" and len(people) > 2:
        raise InputError("标记为双人会话，实际出现超过两个发言人。请核对账号。")
    return Transcript(
        tuple(messages),
        kind or ("group" if len(people) > 2 else "duo"),
        digest.hexdigest(),
        skipped,
        duplicates,
        unmatched,
    )
