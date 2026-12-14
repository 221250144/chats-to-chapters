"""Optional, content-free receipt for text the CLI successfully wrote to stdout.

This measures exposure to the reader. It cannot establish comprehension. Reusing
a receipt with another transcript or date range would silently skip passages.
"""

from __future__ import annotations

import json
import os
import tempfile
from collections import Counter
from pathlib import Path

from .model import InputError
from .scenes import chunks


class ReadingProgress:
    def __init__(self, path: Path, tx, since: str, until: str):
        self.path = path
        self.items = tx.select(since, until)
        self.bounds = {p[0].pos: p[-1].pos for p in chunks(self.items)}
        self.scope = {
            "format": "chapters-progress-v1",
            "source_sha256": tx.digest,
            "since": since,
            "until": until,
        }
        self.seen = set()
        self.previous = None
        if path.is_symlink():
            raise InputError("进度文件不能是符号链接。")
        if path.exists():
            if not path.is_file():
                raise InputError("请指定进度文件路径。")
            raw = path.read_bytes()
            try:
                saved = json.loads(raw.decode("utf-8"))
            except (UnicodeError, ValueError, RecursionError):
                raise InputError("无法识别进度文件，原文件保留。") from None
            if not isinstance(saved, dict) or "starts" not in saved:
                raise InputError("指定文件并非回读进度，原文件保留。")
            starts = saved.pop("starts")
            if saved != self.scope:
                raise InputError("回读进度与当前记录或日期范围不匹配，请另选进度文件。")
            if (
                not isinstance(starts, list)
                or any(type(n) is not int or n not in self.bounds for n in starts)
                or starts != sorted(set(starts))
            ):
                raise InputError("回读进度中的片段编号无效。")
            self.seen = set(starts)
            self.previous = raw
        self.updated = False

    def record(self, rows):
        for row in rows:
            start = row["start"]
            if "lines" not in row or self.bounds.get(start) != row["end"]:
                raise InputError("只能登记完整的正文片段。")
            if start not in self.seen:
                self.seen.add(start)
                self.updated = True

    def save(self):
        if not self.updated:
            return
        payload = {**self.scope, "starts": sorted(self.seen)}
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.path.parent) as tmp:
            new = Path(tmp) / "progress"
            new.write_bytes((json.dumps(payload, separators=(",", ":")) + "\n").encode())
            new.chmod(0o600)
            if self.previous is None:
                # Never replace another file that appeared during a first read.
                try:
                    os.link(new, self.path)
                except FileExistsError:
                    raise InputError("进度文件已被另一操作创建，请重新读取。") from None
            else:
                if self.path.is_symlink() or self.path.read_bytes() != self.previous:
                    raise InputError("进度文件已被另一操作修改，请重新读取。")
                os.replace(new, self.path)

    def summary(self, book):
        counts = Counter()
        days = set()
        shown = set()
        for start in self.seen:
            day = self.items[start - self.items[0].pos].day
            days.add(day)
            counts[day[:4]] += self.bounds[start] - start + 1
            shown.update(range(start, self.bounds[start] + 1))
        all_days = {m.day for m in self.items}
        totals = Counter(m.day[:4] for m in self.items)
        cited = {p for piece in book.pieces for p in piece.lines}
        missing = sorted(cited - shown)
        return {
            "shown_messages": len(shown),
            "total_messages": len(self.items),
            "shown_passages": len(self.seen),
            "total_passages": len(self.bounds),
            "shown_days": len(days),
            "total_days": len(all_days),
            "shown_months": len({d[:7] for d in days}),
            "total_months": len({d[:7] for d in all_days}),
            "years": {y: {"shown": counts[y], "total": n} for y, n in totals.items()},
            "unseen_evidence_count": len(missing),
            "unseen_evidence": missing[:30],
        }


def attach_progress(args, tx, since, until):
    """Only opt-in CLI calls with a bound manuscript can access the sidecar."""
    if args.progress is None:
        if getattr(args, "unseen", False):
            raise InputError("--unseen 需要 --progress 和 --config。")
        return None
    if args.config is None:
        raise InputError("使用进度需要 --config 绑定书稿和范围。")
    args.receipt = ReadingProgress(args.progress, tx, since, until)
    return args.receipt
