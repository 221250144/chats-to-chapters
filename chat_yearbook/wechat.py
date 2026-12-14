"""Read a selected, single WeChat merged-forward transcript. Never extract attachments."""

from __future__ import annotations

import io
import re
import stat
import zipfile
import zlib
from datetime import datetime
from pathlib import PurePosixPath

from .model import CN, InputError, Record

_DATE = re.compile(r"([0-9]{4})年([0-9]{1,2})月([0-9]{1,2})日 ([0-9]{2}):([0-9]{2})")
_MEDIA = re.compile(r"\[(?:图片|视频|语音|文件|动画表情|表情包|语音通话|视频通话)\]")
_LIMIT = 64 * 1024 * 1024


def _records(lines, kind):
    """Keep file order within a minute. Names are display labels, not account IDs."""
    sender = ""
    stamp = None
    body = []

    def finish():
        if stamp is None:
            raise InputError("微信 TXT 的昵称后应紧接一行中文日期和时间，请检查是否截断。")
        text = "\n".join(body).strip("\n")
        return Record(stamp, sender, text, kind=kind) if text.strip() else None

    for lineno, value in enumerate(lines, 1):
        line = value.rstrip("\r\n")
        if "\x00" in line:
            raise InputError("微信 TXT 含无效字符，请使用原始 UTF-8 文本。")
        if line.startswith("·"):
            if sender:
                yield finish()
            sender = line[1:]
            if not sender.strip():
                raise InputError(f"微信 TXT 第 {lineno} 行没有昵称。")
            stamp = None
            body = []
        elif not sender:
            if line.strip():
                raise InputError("需要微信合并转发的聊天记录.txt，首行应为“·昵称”。")
        elif stamp is None:
            match = _DATE.fullmatch(line)
            if not match:
                raise InputError(f"微信 TXT 第 {lineno} 行应为日期时间，如 2025年5月6日 09:10。")
            try:
                stamp = datetime(*map(int, match.groups()), tzinfo=CN)
                if not 1970 <= stamp.year < 2100:
                    raise ValueError
            except ValueError:
                raise InputError(f"微信 TXT 第 {lineno} 行日期或时间无效。") from None
        elif not _MEDIA.fullmatch(line.strip()):
            body.append(line)
    if not sender:
        raise InputError("微信 TXT 为空或缺少消息头。")
    yield finish()


def _transcript(archive):
    candidates = []
    for entry in archive.infolist():
        name = PurePosixPath(entry.filename.replace("\\", "/"))
        if name.name != "聊天记录.txt" or entry.is_dir():
            continue
        if name.is_absolute() or ".." in name.parts or stat.S_ISLNK(entry.external_attr >> 16):
            raise InputError("微信 ZIP 中的文本路径无效，请另选原始文本。")
        candidates.append(entry)
    if len(candidates) != 1:
        raise InputError("微信 ZIP 需要恰好一份聊天记录.txt，请单独选择一个会话的一份原始文本。")
    entry = candidates[0]
    if entry.flag_bits & 1 or entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise InputError("微信 ZIP 已加密或压缩方式不支持，请单独选择原始 TXT。")
    if entry.file_size > _LIMIT:
        raise InputError("微信 ZIP 内的聊天文本超过 64 MiB，请单独选择原始 TXT。")
    return entry


def read_wechat(path, *, group=False):
    kind = "group" if group else ""
    if path.suffix.lower() != ".zip":
        with path.open(encoding="utf-8-sig") as fp:
            yield from _records(fp, kind)
        return
    try:
        with zipfile.ZipFile(path) as archive:
            with archive.open(_transcript(archive)) as raw:
                with io.TextIOWrapper(raw, encoding="utf-8-sig") as fp:
                    yield from _records(fp, kind)
    except (zipfile.BadZipFile, RuntimeError, EOFError, zlib.error):
        raise InputError("无法读取微信 ZIP，请检查文件是否完整，或直接使用聊天记录.txt。") from None
