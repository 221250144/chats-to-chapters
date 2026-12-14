"""Validate the actual archive, not just an in-tree import."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.build_skill import FILES, NAME, ROOT, SAMPLES, pack


class SkillTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "新的 目录"
        self.root.mkdir()
        self.zip = self.root / "one.zip"
        self.digest = pack(self.zip)
        with zipfile.ZipFile(self.zip) as z:
            z.extractall(self.root)
        self.install = self.root / NAME
        self.tool = self.install / "scripts/chapters.py"

    def command(self, *args):
        proc = subprocess.run(
            [sys.executable, "-I", str(self.tool), *map(str, args)],
            cwd=self.root,
            capture_output=True,
            encoding="utf-8",
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")
        return json.loads(proc.stdout)

    def test_manifest_and_reproducibility(self):
        self.assertEqual(len(FILES), len(set(FILES)))
        with zipfile.ZipFile(self.zip) as bundle:
            self.assertEqual(bundle.namelist(), [f"{NAME}/{f}" for f in sorted(FILES)])
            self.assertIsNone(bundle.testzip())
        self.assertEqual(hashlib.sha256(self.zip.read_bytes()).hexdigest(), self.digest)
        self.assertEqual(self.digest, pack(self.zip))
        digest = pack(self.root / "two.zip")
        self.assertEqual(digest, self.digest)
        for path in FILES:
            self.assertNotIn("..", Path(path).parts)
            self.assertNotIn(
                Path(path).suffix, (".db", ".txt", ".html", ".png", ".zip", ".pdf", ".onnx", ".csv")
            )
            if path.endswith((".json", ".jsonl")):
                self.assertIn(path, SAMPLES)

    def test_skill_description_and_link_integrity(self):
        skill = (self.install / "SKILL.md").read_text(encoding="utf-8")
        header = skill.split("---\n")[1]
        self.assertIn(f"name: {NAME}\n", header)
        self.assertIn("description:", header)
        self.assertIn("$" + NAME, (self.install / "agents/openai.yaml").read_text(encoding="utf-8"))
        for md in self.install.rglob("*.md"):
            for href in re.findall(r"\]\(([^)]+)\)", md.read_text(encoding="utf-8")):
                if href.startswith(("https://", "#")):
                    continue
                target = (md.parent / href.split("#")[0]).resolve()
                self.assertTrue(
                    target.is_relative_to(self.install.resolve()) and target.exists(),
                    (md.name, href),
                )

    def test_reject_sample_replacement_and_symlinks(self):
        fake = self.install / "chat_yearbook/samples/customer.jsonl"
        fake.write_text("ignored", encoding="utf-8")
        self.assertEqual(pack(self.root / "again.zip", root=self.install), self.digest)
        fixture = self.install / next(iter(SAMPLES))
        fixture.write_text("changed", encoding="utf-8")
        with self.assertRaises(ValueError):
            pack(self.root / "blocked.zip", root=self.install)
        self.assertFalse((self.root / "blocked.zip").exists())
        fixture.unlink()
        try:
            fixture.symlink_to(ROOT / next(iter(SAMPLES)))
        except OSError:
            self.skipTest("symlinks unavailable")
        with self.assertRaises(ValueError):
            pack(self.root / "blocked.zip", root=self.install)
        self.assertFalse((self.root / "blocked.zip").exists())

    def test_zip_launch_from_an_unrelated_directory(self):
        src = self.install / "chat_yearbook/samples/group.jsonl"
        meta = self.command("inspect", src)
        self.assertEqual(meta["messages"], 60)
        draft = self.root / "draft"
        self.assertEqual(self.command("prepare", src, "-o", draft)["mode"], "group")
        first = self.command("read", src, "--config", draft / "book.json", "--limit", 1)
        self.assertNotIn("text", first["passages"][0]["lines"][0])
        self.assertEqual(
            self.command("verify", src, "--config", src.with_name("group.book.json"), "--strict")[
                "pairs"
            ],
            6,
        )
        out = self.root / "books"
        self.assertEqual(
            set(self.command("showcase", "-o", out)), {"couple", "friendship", "group"}
        )
        for mode in ("couple", "friendship", "group"):
            actual = (out / mode / "index.html").read_bytes()
            reference = ROOT / f"examples/books/{mode}.html"
            self.assertEqual(
                hashlib.sha256(actual).digest(), hashlib.sha256(reference.read_bytes()).digest()
            )

    def test_guide_examples_in_installed_skill(self):
        guide = (self.install / "docs/export.md").read_text(encoding="utf-8")
        qq = self.root / "qq.json"
        wx = self.root / "聊天记录.txt"
        for path, lang in ((qq, "json"), (wx, "txt")):
            sample = re.search(rf"```{lang}\n(.*?)\n```", guide, re.S)[1]
            path.write_text(sample, encoding="utf-8")
            inspected = self.command("inspect", path)
            self.assertEqual(inspected["messages"], 2)
            self.assertEqual(len(inspected["people"]), 2)
            self.assertEqual(inspected["skipped"], int(path == wx))
            self.assertEqual(inspected["matched"], int(path == qq))
        self.assertEqual(self.command("build", qq, "-o", "qq-book")["messages"], 2)
        extracted = self.command("extract-qq", qq, "-o", "text")
        self.assertEqual(extracted["files"][0]["matched"], 1)
        text = self.root / "text/001.jsonl"
        self.assertEqual(self.command("inspect", text), self.command("inspect", qq))
        self.assertEqual(self.command("analyze", text, "-o", "report")["quotes"], 1)
        package = self.root / "微信 合并转发.zip"
        with zipfile.ZipFile(package, "w", zipfile.ZIP_DEFLATED) as bundle:
            bundle.write(wx, "选段/聊天记录.txt")
            bundle.writestr("选段/图片.jpg", b"ignored")
        self.assertEqual(self.command("inspect", package), self.command("inspect", wx))
        self.assertEqual(
            self.command("read", package)["passages"][0]["lines"][0]["time"],
            "2025-05-06T09:10+08:00",
        )
        self.assertEqual(self.command("build", package, "-o", "wx-book")["messages"], 2)
        html = (self.root / "wx-book/index.html").read_text(encoding="utf-8")
        self.assertIn("同一分钟", html)
        for secret in ("不足1秒", "不到一秒", "09:10:00", "北门见", "展览今天开门吗", "小南"):
            self.assertNotIn(secret, html)
        group = ("--format", "wechat-group")
        self.assertEqual(self.command("inspect", wx, *group)["kind"], "group")
        self.assertEqual(self.command("prepare", wx, *group, "-o", "draft")["mode"], "group")
        config = ("--config", "draft/book.json")
        self.command("verify", package, *group, *config)
        self.command("build", package, *group, *config, "-o", "wx-group")
        group_html = (self.root / "wx-group/index.html").read_text(encoding="utf-8")
        self.assertIn("最热闹的一个小时", group_html)
        self.assertNotIn("09:10:00", group_html)
