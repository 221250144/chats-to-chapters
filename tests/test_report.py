import csv
import hashlib
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from html.parser import HTMLParser
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from chat_yearbook import (
    InputError,
    Record,
    draft,
    export,
    load,
    load_config,
    normalize,
    parse_time,
)
from chat_yearbook.cli import main
from chat_yearbook.notes import validate

SAMPLES = Path(__file__).resolve().parents[1] / "chat_yearbook" / "samples"


def snapshot(path):
    return {
        f.relative_to(path).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
        for f in path.rglob("*")
        if f.is_file()
    }


class CheckPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.forbidden = []
        self.svgs = 0

    def handle_starttag(self, tag, attrs):
        self.svgs += tag == "svg"
        if tag in ("script", "iframe", "img", "object", "link", "a", "form", "base"):
            self.forbidden.append(tag)
        for key, _ in attrs:
            if key.startswith("on") or key in ("src", "href"):
                self.forbidden.append(key)


class Reports(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.dest = self.home / "result"
        self.rows = [
            Record(
                parse_time(1700000000),
                "ID-DO-NOT-SHARE",
                "ORIGINAL _abc_ <script>unsafe()</script>",
                "external-1",
            ),
            Record(
                parse_time(1700000022),
                "SECOND-ACCOUNT",
                "EXCLUDED-CONTENT",
                "external-2",
                "external-1",
            ),
        ]
        self.tx = normalize(self.rows)
        self.cfg = draft(self.tx)
        self.cfg["readings"] = [{"title": "一次来回", "body": "看这条", "lines": [1]}]

    def test_private_default(self):
        data = export(self.tx, self.dest)
        self.assertEqual(json.loads((self.dest / "metrics.json").read_text(encoding="utf-8")), data)
        self.assertEqual(len(snapshot(self.dest)), 15)
        for path in self.dest.rglob("*"):
            if path.is_file():
                content = path.read_text(encoding="utf-8")
                for secret in (
                    "ID-DO-NOT-SHARE",
                    "SECOND-ACCOUNT",
                    "ORIGINAL",
                    "EXCLUDED-CONTENT",
                    "external-1",
                    self.tx.digest,
                ):
                    self.assertNotIn(secret, content)
        with (self.dest / "edges.csv").open(encoding="utf-8") as f:
            self.assertEqual(list(csv.reader(f)), [["from", "to", "quotes"], ["P2", "P1", "1"]])
        with self.assertRaises(InputError):
            export(self.tx, self.dest, include_quotes=True)

    def test_quote_opt_in_escaping(self):
        payload = "</title><img src=xx onerror=alert(1)><!--"
        self.cfg.update(
            title=payload, aliases={"P1": "<script>", "P2": "=SUM(1)"}, terms=["A&B", "<>"]
        )
        self.cfg["readings"][0]["body"] = "![not an image](https://example.invalid/)"
        export(self.tx, self.dest, config=self.cfg)
        self.assertNotIn("ORIGINAL", (self.dest / "report.html").read_text(encoding="utf-8"))
        opt = self.home / "selected"
        export(self.tx, opt, config=self.cfg, include_quotes=True)
        for path in opt.rglob("*"):
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("EXCLUDED-CONTENT", text)
            self.assertEqual("ORIGINAL" in text, path.suffix in (".html", ".md"))
            if path.suffix in (".csv", ".json"):
                self.assertNotIn("SUM(1)", text)
            if path.suffix == ".csv":
                self.assertNotIn("A&B", text)
            if path.suffix == ".svg":
                root = ElementTree.fromstring(text)
                self.assertTrue(root.tag.endswith("}svg"))
                self.assertNotIn("<script>", text)
        html = (opt / "report.html").read_text(encoding="utf-8")
        parser = CheckPage()
        parser.feed(html)
        self.assertEqual(parser.forbidden, [])
        self.assertEqual(parser.svgs, 9)
        self.assertIn("&lt;script&gt;", html)
        md = (opt / "report.md").read_text(encoding="utf-8")
        self.assertNotIn("![not an image]", md)
        self.assertNotIn("<script>", md)

    def test_data_change_invalidates_positional_notes(self):
        for tx in [
            normalize(self.rows[::-1] + [Record(parse_time(1), "n", "background")]),
            normalize([Record(self.rows[0].at, "other", "one"), self.rows[1]]),
            normalize([*self.rows, Record(parse_time(1740000000), "ID-DO-NOT-SHARE", "new")]),
        ]:
            with self.assertRaises(InputError):
                export(tx, self.dest, config=self.cfg, include_quotes=True)
        self.assertFalse(self.dest.exists())
        self.assertEqual(normalize(self.rows[::-1]).digest, self.tx.digest)

    def test_reject_invalid_notes(self):
        row = self.cfg["readings"][0]
        for fields in [
            {"unknown": "x"},
            {"title": "a\nb"},
            {"terms": "test"},
            {"terms": ["same", "same"]},
            {"aliases": {"P1": "P2"}},
            {"aliases": {"P3": "third"}},
            {"readings": [{**row, "text": "fabrication"}]},
            {"readings": "fake"},
            *[
                {"readings": [{**row, "lines": seq}]}
                for seq in ([0], [1, 1], [3], [2, 1], ["1"], [True], [])
            ],
        ]:
            with self.assertRaises(InputError):
                validate(self.tx, {**self.cfg, **fields})
        p = self.home / "test.json"
        p.write_bytes(b'{"title":"A","title":"B"}')
        with self.assertRaises(InputError):
            load_config(p)
        with self.assertRaises(InputError):
            validate(
                load(SAMPLES / "duo.jsonl"), load_config(SAMPLES / "duo.json"), since="2024-01-01"
            )

    def test_exports_are_repeatable_and_cannot_clobber(self):
        export(self.tx, self.dest)
        first = snapshot(self.dest)
        export(self.tx, self.dest)
        self.assertEqual(snapshot(self.dest), first)
        with self.assertRaises(InputError):
            export(self.tx, self.dest, config=self.cfg)
        self.assertEqual(snapshot(self.dest), first)
        (self.dest / "notes.md").write_bytes(b"manual")
        with self.assertRaises(InputError):
            export(self.tx, self.dest)
        self.assertEqual((self.dest / "notes.md").read_bytes(), b"manual")
        with (
            patch("chat_yearbook.report.figures", side_effect=RuntimeError("synthetic failure")),
            self.assertRaises(RuntimeError),
        ):
            export(self.tx, self.home / "interrupted")
        self.assertFalse((self.home / "interrupted").exists())

    def test_edge_cases_in_svg(self):
        only = normalize([Record(parse_time("2024-02-29 09:30"), "A", "🙂")])
        export(only, self.dest)
        many = normalize(Record(parse_time(1710000000 + i), str(i), "x") for i in range(21))
        export(many, self.home / "large")
        for path in self.home.rglob("*.svg"):
            ElementTree.parse(path)


class Commands(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.path = self.home / "test.jsonl"
        self.path.write_bytes(b'{"time":1700000000,"sender":"PERSONAL-ID","text":"PRIVATE-LINE"}\n')

    def call(self, *args, status=0):
        out, err = StringIO(), StringIO()
        with redirect_stderr(err), redirect_stdout(out):
            result = main([str(a) for a in args])
        self.assertEqual(result, status, err.getvalue())
        if status:
            self.assertNotIn("PERSONAL-ID", err.getvalue())
            self.assertNotIn("PRIVATE-LINE", err.getvalue())
            self.assertNotIn(str(self.home), err.getvalue())
            self.assertEqual(out.getvalue(), "")
            return err.getvalue()
        self.assertEqual(err.getvalue(), "")
        return json.loads(out.getvalue())

    def test_demo(self):
        output = self.home / "demo"
        data = self.call("demo", "-o", output)
        self.assertEqual((data["group"]["messages"], data["duo"]["messages"]), (60, 53))
        self.assertEqual(len(snapshot(output)), 30)
        self.assertEqual(self.call("demo", "-o", output), data)
        duo = (output / "duo" / "report.html").read_text(encoding="utf-8")
        group = (output / "group" / "report.html").read_text(encoding="utf-8")
        self.assertIn("堤岸", duo)
        self.assertNotIn("交接表", duo)
        self.assertIn("交接表", group)
        self.assertNotIn("堤岸", group)

    def test_cli(self):
        summary = self.call("inspect", self.path)
        self.assertNotIn("PERSONAL", str(summary))
        self.assertEqual(summary["people"]["P1"]["first_pos"], 1)
        self.assertNotIn("PRIVATE", str(self.call("scenes", self.path)))
        self.assertIn("PRIVATE-LINE", str(self.call("scenes", self.path, "--at", 1, "--show-text")))
        notes = self.home / "config.json"
        self.call("init", self.path, "-o", notes)
        self.assertNotIn("PRIVATE-LINE", notes.read_text(encoding="utf-8"))
        self.call("init", self.path, "-o", notes, status=2)
        self.assertEqual(
            self.call("analyze", self.path, "--config", notes, "-o", self.home / "report")[
                "messages"
            ],
            1,
        )
        self.call("inspect", self.home / "missing.json", status=1)
        self.path.write_bytes(b'{"text":"PRIVATE-LINE", "sender":"PERSONAL-ID", "time":"bad"}')
        self.call("inspect", self.path, status=2)
