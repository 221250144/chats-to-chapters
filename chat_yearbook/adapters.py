"""Readers for generic chat, QQ, WeChat merged forwards and ChatLab 0.0.2."""

from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Optional

from .model import CN, InputError, Record, Transcript, normalize
from .wechat import read_wechat

FORMATS = ("auto", "jsonl", "json", "csv", "qce", "chatlab", "wechat", "wechat-group")


def _id(value) -> str:
    if value is None or value == "":
        return ""
    if type(value) not in (str, int) or not str(value).strip():
        raise InputError("标识应为非空字符串或整数。")
    return str(value)


def parse_time(value, unit="auto") -> datetime:
    """Naive input has a fixed UTC+08:00 meaning, never the host timezone."""
    if isinstance(value, str) and re.fullmatch(r"[0-9]+", value):
        value = int(value)
    if type(value) is int:
        millis = unit == "ms" or (unit == "auto" and value >= 100_000_000_000)
        if unit == "ms" and 1_000_000_000 <= value < 10_000_000_000:
            raise InputError("QCE 时间应为毫秒。")
        try:
            dt = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(
                milliseconds=value if millis else value * 1000
            )
        except OverflowError:
            raise InputError("时间戳无效。") from None
    elif (
        unit == "auto"
        and isinstance(value, str)
        and re.fullmatch(
            r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-]\d\d:\d\d)?", value
        )
    ):
        try:
            if re.search(r"[+-]\d\d:\d\d$", value) and (
                int(value[-2:]) > 59
                or int(value[-5:-3]) > 14
                or (int(value[-5:-3]) == 14 and int(value[-2:]))
            ):
                raise ValueError
            # CPython 3.9 accepts exactly three or six fractional digits.
            value = re.sub(r"\.(\d{1,6})", lambda m: "." + m[1].ljust(6, "0"), value)
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if not dt.tzinfo:
                dt = dt.replace(tzinfo=CN)
        except ValueError:
            raise InputError("日期或时区无效。") from None
    else:
        raise InputError("需要 ISO 日期时间或 Unix 时间戳。")
    if not 1970 <= dt.year < 2100:
        raise InputError("年份或时间单位无效。")
    return dt


def _kind(value):
    if value in (None, ""):
        return ""
    if str(value) in ("1", "duo", "friend", "private", "temp"):
        return "duo"
    if str(value) in ("2", "group"):
        return "group"
    raise InputError("无法识别会话类型。")


def _scope(row, header=""):
    fields = ("platform", "account_id", "conversation", "conversation_id", "conversationId", "room")
    return json.dumps([header, *(_id(row.get(k)) for k in fields)], ensure_ascii=False)


def _skip(row):
    flags = row.get("flags", {})
    if not isinstance(flags, dict):
        raise InputError("flags 应为对象。")
    for key in ("system", "recalled"):
        for flag in (row.get(key), flags.get(key)):
            if flag is True or flag in ("true", "1") or (type(flag) is int and flag == 1):
                return True
            if (
                flag is not None
                and flag is not False
                and flag not in ("false", "0", "")
                and not (type(flag) is int and flag == 0)
            ):
                raise InputError("系统或撤回标记不明确。")
    return False


def _text(row, fmt):
    if fmt == "qce":
        parts = []
        quote = {}
        elements = row["content"]["elements"]
        if not isinstance(elements, list):
            raise InputError("需要 QCE 普通 JSON 的消息元素列表。")
        for el in elements:
            typ = el["type"]
            data = el.get("data") or {}
            if typ == "system":
                return "", {}
            if typ == "text":
                parts.append(data["text"])
            if typ == "at" and data.get("name"):
                parts.append("@" + data["name"])
            if typ == "reply" and not quote:
                quote = data
        return "".join(parts), quote
    if fmt == "chatlab":
        if type(row["type"]) is not int:
            raise InputError("ChatLab type 应为数字。")
        if row["type"] != 0:
            return "", {}
        return row.get("content") or "", {"messageId": row.get("replyToMessageId")}
    if row.get("type") not in (None, 0, "", "0", "text") or any(
        k in row for k in ("authored_text", "messages", "chatInfo", "chatlab", "payload")
    ):
        raise InputError("通用格式只接收直接文字。")
    quoted = row.get("quoted_text") or []
    if not isinstance(quoted, list) or len(quoted) > 1:
        raise InputError("一次只支持一条引用，不能将多条引文合成一条关系。")
    return row["text"], (
        quoted[0] if quoted else {"messageId": row.get("replyTo", row.get("reply_to"))}
    )


def _rows(items, fmt, header=None) -> Iterator[Optional[Record]]:
    header = header or {}
    state = None
    for n, row in enumerate(items, 1):
        try:
            if not isinstance(row, dict) or None in row or (fmt == "csv" and None in row.values()):
                raise InputError("记录必须是对象，CSV 列数须与表头一致。")
            if row.get("_type") == "header":
                if (
                    n != 1
                    or header
                    or fmt not in ("jsonl", "chatlab")
                    or row.get("chatlab", {}).get("version") != "0.0.2"
                ):
                    raise InputError("检测到多份会话或不支持的 ChatLab 版本。")
                header = row.get("meta", {})
                if not isinstance(header, dict) or header.get("type") not in ("group", "private"):
                    raise InputError("ChatLab 文件头缺少会话类型。")
                fmt = "chatlab"
                continue
            if fmt == "chatlab" and not header:
                raise InputError("ChatLab 缺少文件头。")
            if fmt == "chatlab" and row.get("_type") == "member":
                continue
            if "_type" in row and not (fmt == "chatlab" and row["_type"] == "message"):
                raise InputError("JSONL 行类型不匹配，请检查文件头。")
            if row.get("export_schema", "qq-text-v2") != "qq-text-v2":
                raise InputError("无法识别 export_schema。")
            kind = _kind(row.get("conversation_type", header.get("type") or header.get("chatType")))
            room = _scope(
                row, _id(header.get("peerUid") or header.get("peerUin") or header.get("groupId"))
            )
            shape = (kind, room)
            if state is not None and state != shape:
                raise InputError("会话标识或类型不一致，请按会话拆分文件。")
            state = shape
            if _skip(row):
                yield None
                continue
            text, quote = _text(row, fmt)
            if not isinstance(text, str):
                raise InputError("正文类型不正确。")
            if not text.strip():
                yield None
                continue
            sender = row["sender"]
            check = ""
            if isinstance(sender, dict) and fmt != "chatlab":
                check = _id(sender.get("uin"))
                sender = sender.get("uid") or (check if check != "0" else "")
            elif fmt == "qce":
                raise InputError("QCE 缺少发送者对象。")
            sender = _id(sender)
            if not sender:
                raise InputError("缺少稳定的发送者标识。")
            key = (
                row.get("platformMessageId")
                if fmt == "chatlab"
                else row.get("message_id", row.get("id"))
            )
            at = parse_time(
                row.get("timestamp", row.get("time")),
                {"qce": "ms", "chatlab": "s"}.get(fmt, "auto"),
            )
            yield Record(
                at,
                sender,
                text,
                _id(key),
                _id(quote.get("messageId")),
                check,
                _id(quote.get("senderUin")),
                room,
                kind,
            )
        except InputError as exc:
            raise InputError(f"记录 {n}：{exc}") from None
        except (AttributeError, KeyError, ValueError, IndexError, TypeError):
            raise InputError(f"记录 {n} 字段缺失或类型不符。") from None


def _object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise InputError("JSON 对象中存在重复字段。")
    return obj


def _jsonl(fp):
    for i, line in enumerate(fp, 1):
        if line.strip():
            try:
                yield json.loads(line, object_pairs_hook=_object)
            except (ValueError, RecursionError):
                raise InputError(f"第 {i} 行不是有效的 JSON。") from None


def _read(fp, fmt, suffix):
    if fmt == "auto":
        fmt = {".csv": "csv", ".json": "json", ".jsonl": "jsonl", ".ndjson": "jsonl"}.get(suffix)
    if fmt not in FORMATS:
        raise InputError("请指定文件格式。")
    if fmt == "csv":
        data = csv.DictReader(fp, strict=True)
        names = data.fieldnames or []
        if (
            len(names) != len(set(names))
            or not {"sender", "text"} <= set(names)
            or not ({"time", "timestamp"} & set(names))
        ):
            raise InputError("CSV 需要 time、sender、text，列名不可重复。")
        yield from _rows(data, fmt)
        return
    if fmt == "jsonl" or (fmt == "chatlab" and suffix in (".jsonl", ".ndjson")):
        yield from _rows(_jsonl(fp), fmt)
        return
    data = json.load(fp, object_pairs_hook=_object)
    if isinstance(data, dict) and "chatInfo" in data and "chunked" in data:
        raise InputError("这是 QCE 分块清单，请在导出选项中选择普通单文件 JSON。")
    if isinstance(data, list) and fmt == "json":
        yield from _rows(data, fmt)
    elif isinstance(data, dict) and isinstance(data.get("messages"), list):
        if "chatInfo" in data and fmt in ("json", "qce") and isinstance(data["chatInfo"], dict):
            yield from _rows(data["messages"], "qce", data["chatInfo"])
        elif fmt in ("json", "chatlab") and data.get("chatlab", {}).get("version") == "0.0.2":
            meta = data.get("meta")
            if not isinstance(meta, dict) or meta.get("type") not in ("group", "private"):
                raise InputError("ChatLab 文件头缺少会话类型。")
            yield from _rows(data["messages"], "chatlab", meta)
        else:
            raise InputError("无法识别导出格式，请检查 JSON 文件头。")
    elif isinstance(data, dict) and fmt == "json" and "text" in data:
        yield from _rows([data], fmt)
    else:
        raise InputError("请使用单会话 JSON、JSONL 或 CSV。")


def load(path, *, fmt="auto", zone=CN) -> Transcript:
    """Read only the requested path. File extension selects the generic container."""
    path = Path(path)
    try:
        if fmt in ("wechat", "wechat-group") or (
            fmt == "auto" and path.suffix.lower() in (".txt", ".zip")
        ):
            return normalize(
                read_wechat(path, group=fmt == "wechat-group"), zone=zone, minute_precision=True
            )
        with path.open(encoding="utf-8-sig", newline="") as fp:
            return normalize(_read(fp, fmt, path.suffix.lower()), zone=zone)
    except InputError:
        raise
    except (UnicodeError, ValueError, TypeError, AttributeError, RecursionError, csv.Error):
        raise InputError("文件结构或编码无效，请检查 UTF-8、时间和字段类型。") from None
