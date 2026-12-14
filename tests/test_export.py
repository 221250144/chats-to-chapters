"""Synthetic export boundaries. These tests never need a client or account."""

from __future__ import annotations

import io
import json
import stat
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from chat_yearbook import InputError, analyze, export, load
from chat_yearbook.cli import main
from chat_yearbook.extract import extract_qq, inspect_transcript


class ExportFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def source(self, name, body):
        if not isinstance(body, str):
            body = json.dumps(body, ensure_ascii=False)
        path = self.root / name
        path.write_bytes(body.encode("utf-8-sig"))
        return path

    def rejected(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(map(str, args)))
        self.assertEqual(code, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertNotIn("PRIVATE", err.getvalue())
        return err.getvalue()


class WeChatTests(ExportFiles):
    body = "·PRIVATE甲\n2025年1月3日 08:40\n出发吗\n\n·乙\n2025年1月3日 08:40\n好\n北门见\n"

    def test_order_stability_no_dedup_and_precision(self):
        body = self.body + "·乙\n2025年1月3日 08:40\n好\n北门见\n"
        body += "·PRIVATE甲\n2025年1月3日 08:42\n[图片]这几个字在正文里\n"
        body += "·乙\n2025年1月3日 08:39\n[文件]\n[表情包]\n"
        src = self.source("转发.TXT", body.replace("\n", "\r\n"))
        tx = load(src)
        self.assertEqual(tx.kind, "duo")
        self.assertEqual((tx.skipped, tx.duplicates, tx.unmatched), (1, 0, 0))
        self.assertEqual([m.who for m in tx.messages], ["P1", "P2", "P2", "P1"])
        self.assertEqual(tx.messages[1].text, "好\n北门见")
        self.assertEqual(tx.messages[2].text, tx.messages[1].text)
        self.assertEqual(tx.messages[3].text, "[图片]这几个字在正文里")
        inspected = inspect_transcript(tx)
        self.assertNotIn("PRIVATE", str(inspected))
        self.assertEqual(inspected["sender_basis"], "display_name")
        self.assertEqual(inspected["first"], "2025-01-03T08:40+08:00")
        data = analyze(tx)
        self.assertEqual(data["time_precision"], "minute")
        self.assertEqual(data["people"]["P2"]["median_gap_seconds"], 0)
        self.assertEqual(data["people"]["P1"]["median_gap_seconds"], 120)
        self.assertEqual(data["edges"], [])
        report = self.root / "report"
        export(tx, report)
        html = (report / "report.html").read_text(encoding="utf-8")
        self.assertIn("分钟", html)
        self.assertNotIn("秒", html)
        self.assertNotIn("08:40:00", html)

    def test_single_sender_group_and_time_sort(self):
        src = self.source("solo.txt", "·甲\n2025年12月31日 23:59\n收到\n")
        self.assertIn("仅一人", inspect_transcript(load(src))["notice"])
        self.assertEqual(load(src, fmt="wechat-group").kind, "group")
        src = self.source("tx.log", self.body + "·丙\n2024年12月31日 23:59\n早一条\n")
        tx = load(src, fmt="wechat")
        self.assertEqual(tx.kind, "group")
        self.assertEqual(tx.messages[0].text, "早一条")
        self.assertEqual(len(tx.select("2025-01-01")), 2)
        self.assertEqual(tx.messages[-1].clock, "08:40")

    def test_malformed_and_media_only_txt(self):
        for text in (
            "",
            "PRIVATE arbitrary logs",
            "·  \n2025年5月1日 11:00\nPRIVATE",
            "·PRIVATE\nnot-a-time",
            "·PRIVATE\n2025年2月29日 01:02\n文字",
            "·PRIVATE\n2100年1月1日 00:00\n文字",
            "·PRIVATE\n2025年1月1日 10:60\n文字",
            "·PRIVATE\n2025年1月1日 10:10\n[语音通话]\n[动画表情]\n[视频]\n",
            self.body + "·PRIVATE",
            self.body + "·PRIVATE\n·PRIVATE\n",
            self.body + "\x00",
        ):
            with self.subTest(sample=text[:5]):
                self.rejected("inspect", self.source("PRIVATE.txt", text))
        bad = self.root / "bad.txt"
        bad.write_bytes(b"\xff\xff")
        self.rejected("inspect", bad)

    def package(self, names, compression=zipfile.ZIP_STORED):
        path = self.root / "PRIVATE.zip"
        with zipfile.ZipFile(path, "w", compression) as archive:
            for name in names:
                archive.writestr(name, self.body)
        return path

    def test_single_zip_member_no_attachment_read_or_extraction(self):
        names = ["nested/聊天记录.txt", "nested/video.mov", "__MACOSX/._聊天记录.txt"]
        src = self.package(names, zipfile.ZIP_DEFLATED)
        expected = load(self.source("source.txt", self.body))
        before = set(self.root.rglob("*"))
        original = zipfile.ZipFile.open
        opened = []

        def trace(archive, item, *args, **kwargs):
            opened.append(item.filename)
            return original(archive, item, *args, **kwargs)

        with mock.patch.object(zipfile.ZipFile, "open", trace):
            self.assertEqual(load(src), expected)
        self.assertEqual(opened, [names[0]])
        self.assertEqual(set(self.root.rglob("*")), before)
        self.assertEqual(load(src, fmt="wechat-group").kind, "group")
        self.assertNotEqual(load(src, fmt="wechat-group").digest, expected.digest)

    def test_corrupt_oversize_ambiguous_and_unsafe_archives(self):
        symlink = zipfile.ZipInfo("聊天记录.txt")
        symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
        for names in (
            [],
            ["readme.txt"],
            ["聊天记录.txt", "sub/聊天记录.txt"],
            ["../聊天记录.txt"],
            [r"PRIVATE\..\聊天记录.txt"],
            ["/聊天记录.txt"],
            [symlink],
        ):
            with self.subTest(names=names):
                self.rejected("inspect", self.package(names))
        self.rejected("inspect", self.source("bad.zip", "PRIVATE"))
        src = self.package(["聊天记录.txt"])
        with mock.patch("chat_yearbook.wechat._LIMIT", 12):
            self.assertIn("64 MiB", self.rejected("inspect", src))
        src.write_bytes(src.read_bytes().replace(b"PRIVATE", b"CHANGED", 1))
        self.assertIn("ZIP", self.rejected("inspect", src))


def _qce(kind, suffix):
    first = {
        "id": "PRIVATEoriginal",
        "sender": {"uid": "PRIVATEa", "uin": "PRIVATE11"},
        "timestamp": 1735689600123,
        "content": {"elements": [{"type": "text", "data": {"text": f"出发{suffix}"}}]},
    }
    reply = {
        "id": "PRIVATEreply",
        "sender": {"uid": "PRIVATEb"},
        "timestamp": 1735689600124,
        "content": {
            "elements": [
                {"type": "reply", "data": {"messageId": first["id"], "senderUin": "PRIVATE11"}},
                {"type": "at", "data": {"name": "小南"}},
                {"type": "text", "data": {"text": " 到了\n北门"}},
                {"type": "forward", "data": {"text": "PRIVATEpreview"}},
            ]
        },
    }
    missing = {
        **first,
        "id": "PRIVATEmissing",
        "timestamp": 1735689600125,
        "content": {
            "elements": [
                {"type": "reply", "data": {"messageId": "PRIVATEabsent"}},
                {"type": "text", "data": {"text": "等一下"}},
            ]
        },
    }
    return {
        "chatInfo": {"type": kind, "peerUid": "PRIVATEroom", "name": "PRIVATEtitle"},
        "messages": [
            reply,
            first,
            first.copy(),
            missing,
            {**first, "recalled": True},
            {**first, "system": True},
            {**first, "content": {"elements": [{"type": "image"}]}},
        ],
    }


class ExtractQQTests(ExportFiles):
    def test_private_batch_roundtrip_audit_and_separation(self):
        sources = [
            self.source("PRIVATE a.json", _qce("private", "甲")),
            self.source("PRIVATE b.json", _qce("group", "乙")),
        ]
        out = self.root / "texts"
        report = extract_qq(sources, out)
        self.assertEqual(extract_qq(sources, out), report)
        self.assertEqual(report["messages"], 6)
        self.assertEqual(
            sorted(x.name for x in out.iterdir()), ["001.jsonl", "002.jsonl", "summary.json"]
        )
        self.assertEqual(json.loads((out / "summary.json").read_text(encoding="utf-8")), report)
        for word in ("PRIVATE", "出发", "到了", "小南"):
            self.assertNotIn(word, str(report))
        for i, audit in enumerate(report["files"]):
            self.assertEqual(audit["messages"], 3)
            self.assertEqual(audit["skipped"], 3)
            self.assertEqual(audit["duplicates"], 1)
            self.assertEqual(audit["matched"], 1)
            self.assertEqual(audit["unmatched"], 1)
            self.assertEqual(audit["people"], 2)
            path = out / audit["file"]
            self.assertNotIn("PRIVATE", path.read_text(encoding="utf-8"))
            tx = load(path)
            original = load(sources[i])
            self.assertEqual(tx.messages, original.messages)
            self.assertEqual(tx.kind, original.kind)
            self.assertEqual(tx.messages[1].text, "@小南 到了\n北门")
            self.assertEqual(analyze(tx), analyze(original))
        merged = self.root / "mixed.jsonl"
        merged.write_bytes((out / "001.jsonl").read_bytes() + (out / "002.jsonl").read_bytes())
        with self.assertRaises(InputError):
            load(merged)

    def test_errors_leave_no_partial_output_or_replacement(self):
        good = self.source("PRIVATE.json", _qce("private", "甲"))
        broken = self.source("bad.json", {"chatInfo": {}, "chunked": {}})
        target = self.root / "out"
        error = self.rejected("extract-qq", good, broken, "-o", target)
        self.assertIn("第 2 份", error)
        self.assertIn("分块", error)
        self.assertIn(
            "第 2 份", self.rejected("extract-qq", good, self.root / "PRIVATE_absent", "-o", target)
        )
        generic = self.source("generic.json", [{"text": "a", "time": 1700000000, "sender": "x"}])
        self.rejected("extract-qq", generic, "-o", target)
        self.assertFalse(target.exists())
        extract_qq([good], target)
        snapshot = {p.name: p.read_bytes() for p in target.iterdir()}
        other = self.source("other.json", _qce("private", "乙"))
        self.rejected("extract-qq", other, "-o", target)
        self.assertEqual({p.name: p.read_bytes() for p in target.iterdir()}, snapshot)
        self.assertEqual(set(self.root.iterdir()), {good, broken, generic, other, target})
