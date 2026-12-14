"""Inspect one conversation or save separate text files from selected QCE JSONs."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from .adapters import load
from .model import InputError, Transcript
from .report import _publish


def inspect_transcript(tx: Transcript) -> dict:
    people = {}
    for m in tx.messages:
        if m.who not in people:
            people[m.who] = {"first_pos": m.pos, "messages": 0}
        people[m.who]["messages"] += 1
    result = {
        "kind": tx.kind,
        "messages": len(tx.messages),
        "first": tx.messages[0].iso_time,
        "last": tx.messages[-1].iso_time,
        "skipped": tx.skipped,
        "duplicates": tx.duplicates,
        "matched": sum(m.target is not None for m in tx.messages),
        "unmatched": tx.unmatched,
        "people": people,
    }
    if tx.messages[0].minute_precision:
        result.update(
            time_precision="minute",
            sender_basis="display_name",
            notice=(
                "微信转发片段只含所选消息。请核对昵称、消息边界和转发内容。"
                "时间精确到分钟，没有可核对的消息 ID。"
                + ("仅一人有文字发言。" if len(people) == 1 else "")
                + ("若来自群聊，请加 --format wechat-group。" if tx.kind == "duo" else "")
            ),
        )
    return result


def _write_text(tx, path):
    # New per-file IDs preserve verified edges without retaining account or message IDs.
    with path.open("x", encoding="utf-8", newline="\n") as out:
        for m in tx.messages:
            row = {
                "conversation": path.stem,
                "conversation_type": tx.kind,
                "id": m.pos,
                "time": m.iso_time,
                "sender": m.who,
                "text": m.text,
            }
            if m.target is not None:
                row["replyTo"] = m.target
            out.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def extract_qq(paths, output):
    """Process one file at a time. Only publish a complete, non-overwriting batch."""
    dest = Path(output)
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    files = []
    with tempfile.TemporaryDirectory(dir=dest.parent) as root:
        staging = Path(root) / "text"
        staging.mkdir(mode=0o700)
        for n, path in enumerate(paths, 1):
            try:
                tx = load(path, fmt="qce")
            except InputError as exc:
                raise InputError(f"第 {n} 份 QQ 导出读取失败。{exc}") from None
            except OSError:
                raise InputError(f"无法打开第 {n} 份 QQ 导出，请检查文件和权限。") from None
            text = staging / f"{n:03d}.jsonl"
            _write_text(tx, text)
            audit = inspect_transcript(tx)
            audit["people"] = len(audit["people"])
            files.append({"file": text.name, **audit})
            del tx
        if not files:
            raise InputError("请选择至少一份 QQ 普通 JSON。")
        summary = {"files": files, "messages": sum(f["messages"] for f in files)}
        (staging / "summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        _publish(staging, dest)
    return summary
