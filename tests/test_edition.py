"""End-to-end checks for the writer's workflow, including sparse and hostile inputs."""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from chat_yearbook import (
    InputError,
    Record,
    analyze,
    compose,
    coverage,
    edition_draft,
    load,
    load_config,
    normalize,
    parse_time,
    prepare,
    resolve,
)
from chat_yearbook.album import _html_pages
from chat_yearbook.cli import main
from chat_yearbook.commands import showcase
from chat_yearbook.edition import _scopes
from chat_yearbook.figures import figures
from chat_yearbook.insights import captions, observations
from chat_yearbook.manuscript import proofread
from chat_yearbook.research import leads, passages

SAMPLES = Path(__file__).resolve().parents[1] / "chat_yearbook" / "samples"


def run(*args, error=False):
    out, err = StringIO(), StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(map(str, args)))
    if error:
        if not code or out.getvalue():
            raise AssertionError("Command should fail without printing JSON")
        return err.getvalue()
    if code or err.getvalue():
        raise AssertionError(err.getvalue())
    return json.loads(out.getvalue())


class EditionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.source = SAMPLES / "duo.jsonl"
        self.tx = load(self.source)
        self.cfg = load_config(SAMPLES / "couple.book.json")
        self.group = load(SAMPLES / "group.jsonl")

    def test_defaults_and_scope(self):
        self.assertEqual(edition_draft(self.tx)["mode"], "friendship")
        self.assertEqual(edition_draft(self.group)["mode"], "group")
        for tx, mode in [(self.tx, "group"), (self.group, "couple"), (self.tx, "other")]:
            with self.assertRaises(InputError):
                edition_draft(tx, mode=mode)
        with self.assertRaises(InputError):
            resolve(self.group, self.cfg)
        for bad in [
            {"since": "2025-01-01"},
            {"title": False},
            {"until": []},
            {"mode": None},
            {"other": 0},
            {"readings": [False]},
        ]:
            with self.subTest(bad=bad), self.assertRaises(InputError):
                resolve(self.tx, {**self.cfg, **bad})

    def test_conservative_quote_selection(self):
        cfg = edition_draft(self.tx)
        cfg["readings"] = [{"title": "甲", "body": "乙", "lines": [1, 2]}]
        self.assertEqual(resolve(self.tx, cfg).pieces[0].quotes, ())
        with self.assertRaises(InputError):
            compose(self.tx, self.tmp / "refused", config=cfg, include_quotes=True)
        self.assertFalse((self.tmp / "refused").exists())
        old = load_config(SAMPLES / "duo.json")
        self.assertEqual(resolve(self.tx, old).pieces[0].quotes, tuple(old["readings"][0]["lines"]))
        cfg["readings"][0]["quotes"] = [2]
        report = compose(self.tx, self.tmp / "plain", config=cfg)
        self.assertEqual(report["included_quotes"], 0)
        report = compose(self.tx, self.tmp / "with", config=cfg, include_quotes=True)
        self.assertEqual(report["included_quotes"], 1)
        for name in ("index.html", "report.md"):
            without = (self.tmp / "plain" / name).read_text(encoding="utf-8")
            with_text = (self.tmp / "with" / name).read_text(encoding="utf-8")
            self.assertNotIn(self.tx.messages[0].text, with_text)
            self.assertNotIn(self.tx.messages[1].text, without)
            self.assertIn(self.tx.messages[1].text, with_text)
            self.assertNotIn(self.tx.digest, with_text)
        self.assertFalse((self.tmp / "with" / "book.json").exists())

    def test_html_only_quote_delivery(self):
        cfg = edition_draft(self.tx)
        cfg["readings"] = [dict(title="甲", body="乙", lines=[1, 2, 3, 4], quotes=[1, 3, 4])]
        book = self.tmp / "notes.json"
        book.write_text(json.dumps(cfg), encoding="utf-8")
        dest = self.tmp / "html"
        out = run("build", self.source, "--config", book, "--html-quotes", "-o", dest)
        self.assertEqual((out["included_quotes"], out["markdown_quotes"]), (3, 0))
        plain = self.tmp / "plain"
        compose(self.tx, plain, config=cfg)
        self.assertEqual((dest / "report.md").read_bytes(), (plain / "report.md").read_bytes())
        page = (dest / "index.html").read_text(encoding="utf-8")
        self.assertEqual(page.count("<blockquote>"), 3)
        self.assertNotIn(self.tx.messages[1].text, page)
        self.assertIn(self.tx.messages[2].text, page)
        with self.assertRaises(InputError):
            compose(self.tx, self.tmp / "bad", config=cfg, include_quotes=True, html_quotes=True)

    def test_spread_samples_across_months_without_breaking_paging(self):
        tx = normalize(
            Record(
                parse_time(f"2024-{m:02d}-{d:02d} 10:00:0{i}"),
                str(i % 2),
                "message",
                key=f"a{m}-{d}-{i}",
                reply=f"a{m}-{d}-0" if i else "",
            )
            for m in range(1, 13)
            for d in range(1, 6)
            for i in range(3)
        )
        page = passages(tx, highlights="2024", limit=4)
        self.assertEqual(page["selection"]["returned_months"], ["2024-01"])
        self.assertTrue(page["next_after"])
        sampled = passages(tx, highlights="2024", limit=4, spread=True)
        self.assertEqual(
            sampled["selection"]["returned_months"], ["2024-01", "2024-05", "2024-08", "2024-12"]
        )
        self.assertIsNone(sampled["next_after"])
        monthly = passages(tx, highlights="2024", limit=12, spread=True)
        self.assertEqual(len(monthly["passages"]), 12)
        self.assertEqual(monthly["selection"]["eligible_months"], 12)
        again = passages(
            tx,
            highlights="2024",
            limit=12,
            spread=True,
            exclude={p["start"] for p in monthly["passages"]},
        )
        self.assertEqual(len(again["passages"]), 12)
        self.assertTrue(all(p not in monthly["passages"] for p in again["passages"]))
        with self.assertRaises(InputError):
            passages(tx, spread=True)
        with self.assertRaises(InputError):
            passages(tx, spread=True, highlights="2024", after=3)
        solo = normalize([Record(parse_time("2024-02-02 07:00:00"), "a", "message")])
        self.assertEqual(passages(solo, highlights="2024", spread=True)["passages"], [])

    def test_progress_across_commands_is_scoped_redacted_and_unique(self):
        receipt = self.tmp / "seen.json"
        config = SAMPLES / "couple.book.json"
        args = (self.source, "--config", config, "--progress", receipt)
        status = run("progress", *args)
        self.assertEqual(status["shown_messages"], 0)
        self.assertGreater(status["unseen_evidence_count"], 0)
        self.assertFalse(receipt.exists())
        self.assertNotIn("text", run("read", *args, "--positions", 2)["passages"][0]["lines"][0])
        run("scenes", *args, "--at", 2)
        self.assertFalse(receipt.exists())
        first = run("read", *args, "--positions", 1, 2, "--show-text")
        self.assertEqual(first["progress"]["shown_messages"], 4)
        self.assertEqual(first["progress"]["shown_passages"], 1)
        self.assertEqual(run("scenes", *args, "--at", 2, "--unseen", "--show-text"), [])
        run("scenes", *args, "--at", 3, "--show-text")
        self.assertEqual(run("progress", *args)["shown_messages"], 4)
        more = run("scenes", *args, "--at", 5, "--show-text")
        self.assertTrue(more[0]["lines"])
        self.assertEqual(
            run("read", *args, "--positions", 3, 7, "--unseen", "--show-text")["passages"], []
        )
        self.assertEqual(run("progress", *args)["shown_messages"], 7)
        found = run("scenes", *args, "--similar", 1, "--unseen", "--limit", 1, "--show-text")
        self.assertTrue(found)
        self.assertGreater(found[0]["start"], 7)
        # No --after required. Repeated requests skip all registered chunks.
        for _ in range(100):
            current = run("read", *args, "--unseen", "--limit", 2, "--show-text")
            if not current["passages"]:
                break
        self.assertFalse(current["passages"])
        finished = run("progress", *args)
        self.assertEqual(finished["shown_messages"], len(self.tx.messages))
        for key in ("messages", "passages", "days", "months"):
            self.assertEqual(finished[f"shown_{key}"], finished[f"total_{key}"])
        self.assertEqual(finished["unseen_evidence"], [])
        self.assertEqual(finished["unseen_evidence_count"], 0)
        decoded = json.loads(receipt.read_text(encoding="utf-8"))
        self.assertEqual(set(decoded), {"source_sha256", "since", "until", "starts", "format"})
        self.assertEqual(len(decoded["starts"]), finished["total_passages"])
        self.assertNotIn("明早", receipt.read_text(encoding="utf-8"))
        self.assertNotIn("相机", str(finished))
        self.assertNotIn(self.tx.digest, str(finished))
        original = receipt.read_bytes()
        other = self.tmp / "changed.json"
        other.write_text(
            json.dumps(dict(edition_draft(self.tx), since="2024-01-01")), encoding="utf-8"
        )
        run(
            "read", self.source, "--config", other, "--progress", receipt, "--show-text", error=True
        )
        run(
            "progress",
            SAMPLES / "group.jsonl",
            "--config",
            SAMPLES / "group.book.json",
            "--progress",
            receipt,
            error=True,
        )
        self.assertEqual(receipt.read_bytes(), original)

    def test_progress_rejects_corruption_and_does_not_assume_consent(self):
        config = SAMPLES / "couple.book.json"
        receipt = self.tmp / "status.json"
        args = (self.source, "--config", config, "--progress", receipt)
        run("read", self.source, "--unseen", error=True)
        run("read", self.source, "--progress", receipt, "--show-text", error=True)
        self.assertFalse(receipt.exists())
        run("read", *args, "--show-text", "--limit", 1)
        valid = json.loads(receipt.read_text(encoding="utf-8"))
        for blob in (
            "bad data",
            "{}",
            json.dumps(self.cfg),
            json.dumps(dict(valid, starts=[2])),
            json.dumps(dict(valid, starts=[1, 1])),
            json.dumps(dict(valid, starts=[True])),
        ):
            receipt.write_text(blob, encoding="utf-8")
            run("read", *args, "--show-text", error=True)
            self.assertEqual(receipt.read_text(encoding="utf-8"), blob)
        receipt.unlink()
        try:
            receipt.symlink_to(config)
        except OSError:
            self.skipTest("symlinks unavailable")
        run("read", *args, "--show-text", error=True)

    def test_progress_respects_scope_and_does_not_record_failed_output(self):
        receipt = self.tmp / "private" / "progress.json"
        cfg = self.tmp / "c.json"
        cfg.write_text(
            json.dumps(dict(edition_draft(self.tx), since="2024-01-01")), encoding="utf-8"
        )
        args = (self.source, "--config", cfg, "--progress", receipt)
        with patch("builtins.print", side_effect=[BrokenPipeError(), None]):
            self.assertEqual(main(list(map(str, ("read", *args, "--show-text")))), 1)
        self.assertFalse(receipt.exists())
        out = run("read", *args, "--highlights", "2024", "--spread", "--limit", 12, "--show-text")
        self.assertNotIn("2023", out["progress"]["years"])
        exact = sum(m.day[:4] >= "2024" for m in self.tx.messages)
        self.assertEqual(run("progress", *args)["total_messages"], exact)
        self.assertEqual(
            out["progress"]["shown_passages"], len(out["selection"]["returned_months"])
        )

    def test_unprompted_callbacks_skip_common_terms_and_never_store_text(self):
        rows = []
        for month in range(1, 16):
            day = f"{2021 + (month - 1) // 12}-{1 + (month - 1) % 12:02d}-07"
            for name, text in (("a", "每天散散步"), ("b", "散步的时候")):
                payload = text + ("折叠的纸飞机" if month in (1, 15) else "")
                rows.append(Record(parse_time(day + " 10:30:00"), name, payload))
        tx = normalize(rows)
        result = leads(tx, clusters=0)["callbacks"]
        self.assertEqual(len(result), 1)
        self.assertEqual((result[0]["before"], result[0]["after"]), (1, 29))
        self.assertGreaterEqual(result[0]["shared_terms"], 2)
        self.assertGreater(result[0]["days"], 365)
        self.assertNotIn("纸飞机", str(result))
        self.assertEqual(leads(tx, since="2021-02-01", clusters=0)["callbacks"], [])
        self.assertEqual(leads(tx, until="2021-01-31", clusters=0)["callbacks"], [])

    def test_scoped_track_highlights_and_intervals(self):
        cfg = dict(edition_draft(self.tx), terms=["相机"], since="2024-01-01")
        book = self.tmp / "b.json"
        book.write_text(json.dumps(cfg), encoding="utf-8")
        args = ["read", self.source, "--config", book]
        track = run(*args, "--track", 1, "--limit", 1)
        seen = []
        while True:
            self.assertNotIn("相机", str(track))
            for scene in track["passages"]:
                seen.extend(scene["matches"])
            if track["next_after"] is None:
                break
            track = run(*args, "--track", 1, "--limit", 1, "--after", track["next_after"])
        self.assertEqual(
            seen, [m.pos for m in self.tx.messages if m.at.year >= 2024 and "相机" in m.text]
        )
        self.assertGreaterEqual(len(seen), 2)
        first = seen[0]
        context = run(*args, "--positions", first, seen[-1], "--context")
        self.assertTrue(
            all(m["time"][:4] >= "2024" for p in context["passages"] for m in p["lines"])
        )
        expected = (
            self.tx.messages[seen[-1] - 1].at - self.tx.messages[first - 1].at
        ).total_seconds()
        self.assertEqual(context["intervals"][0]["seconds"], expected)
        highlights = run(*args, "--highlights", "2024")
        self.assertTrue(highlights["passages"])
        self.assertTrue(
            all(m["time"].startswith("2024-") for p in highlights["passages"] for m in p["lines"])
        )
        for bad in [
            ("--highlights", "2023"),
            ("--highlights", "2024", "--person", "P2"),
            ("--track", 0),
            ("--track", 1, "--positions", first),
            ("--track", 2),
            ("--context",),
        ]:
            run(*args, *bad, error=True)
        run("read", self.source, "--track", 1, error=True)
        report = run("verify", self.source, "--config", book)
        self.assertEqual(report["term_audit"][0]["hits"], len(seen))
        self.assertNotIn("相机", str(report))

    def test_invalid_passages(self):
        for fields in (
            {"kind": "year", "lines": [1, 22]},
            {"kind": "change"},
            {"kind": "profile"},
            {"kind": "pair", "people": ["P1", "P2"], "lines": [1, 3]},
            {"kind": "pair", "people": ["P1", "P1"]},
            {"people": ["P4"]},
            {"quotes": [2, 1]},
            {"quotes": [1, 1]},
            {"quotes": [3]},
            {"quotes": [True]},
            {"quotes": False},
            {"lines": [2, 1]},
            {"kind": "mood"},
            {"text": "fake"},
        ):
            cfg = edition_draft(self.tx)
            cfg["readings"] = [{"title": "甲", "body": "乙", "lines": [1, 2], **fields}]
            with self.subTest(fields=fields), self.assertRaises(InputError):
                resolve(self.tx, cfg)
        cfg["readings"] = [{"title": "甲", "body": "乙", "lines": [1, 2]}] * 2
        with self.assertRaises(InputError):
            resolve(self.tx, cfg)

    def test_strict_is_structural(self):
        cfg = edition_draft(self.group)
        cfg["readings"] = [
            {"title": "小事", "body": "开场", "kind": "profile", "people": ["P1"], "lines": [1]}
        ]
        book = resolve(self.group, cfg)
        status = coverage(self.group, book)
        self.assertEqual(status["missing_years"], [2024, 2025])
        self.assertEqual(status["unprofiled"], ["P2", "P3", "P4"])
        with self.assertRaises(InputError):
            coverage(self.group, book, strict=True)
        cfg["readings"].append(
            {
                "kind": "pair",
                "people": ["P1", "P2"],
                "title": "约定",
                "body": "一起",
                "lines": [1, 2],
            }
        )
        result = coverage(self.group, resolve(self.group, cfg))
        self.assertEqual(result["pairs_without_replies"], [["P1", "P2"]])
        self.assertEqual(result["pairs_with_replies"], 0)
        book = resolve(self.group, load_config(SAMPLES / "group.book.json"))
        result = coverage(self.group, book, strict=True)
        self.assertEqual(
            (result["portraits"], result["pairs"], result["pairs_with_replies"]), (4, 6, 6)
        )
        self.assertEqual(result["unprofiled"], [])
        proof = list(proofread(self.group, book))
        self.assertEqual(len(proof), 14)
        for item, piece in zip(proof, book.pieces):
            self.assertEqual(
                [e["pos"] for e in item["evidence"] if e["selected"]], list(piece.quotes)
            )
            for e in item["evidence"]:
                self.assertEqual(self.group.messages[e["pos"] - 1].text, e["text"])

    def test_prepare_no_text_in_leads_and_edited_draft_survives(self):
        dest = self.tmp / "draft"
        index = prepare(self.group, dest)
        self.assertEqual(index["years"], ["2023", "2024", "2025"])
        for file in dest.iterdir():
            doc = file.read_text(encoding="utf-8")
            self.assertNotIn("旧书摊", doc)
            self.assertNotIn("交接表", doc)
            self.assertNotIn("pine", doc)
        data = load_config(dest / "leads.json")
        for edge in data["directions"]:
            source, target = edge["example"]
            self.assertEqual(self.group.messages[source - 1].target, target)
            self.assertEqual(self.group.messages[source - 1].who, edge["from"])
            self.assertEqual(self.group.messages[target - 1].who, edge["to"])
        for p, info in data["speakers"].items():
            scene = passages(self.group, after=info["passage"] - 1, limit=1)
            self.assertIn(p, {m["who"] for m in scene["passages"][0]["lines"]})
        (dest / "book.json").write_text("draft", encoding="utf-8")
        with self.assertRaises(InputError):
            prepare(self.group, dest)
        self.assertEqual((dest / "book.json").read_text(encoding="utf-8"), "draft")
        self.assertEqual(leads(self.tx, clusters=0)["clusters"], [])
        for val in (-1, True, 31):
            with self.assertRaises(InputError):
                prepare(self.tx, dest, clusters=val)

    def test_cursor_including_long_bursts(self):
        tx = normalize(
            Record(parse_time(1700000000 + j), str(j % 3), "秘密材料") for j in range(97)
        )
        for batch in (1, 2, 30):
            seen = []
            after = 0
            while after is not None:
                page = passages(tx, after=after, limit=batch)
                self.assertNotIn("秘密材料", str(page))
                self.assertLessEqual(len(page["passages"]), batch)
                for item in page["passages"]:
                    seen.extend(line["pos"] for line in item["lines"])
                after = page["next_after"]
            self.assertEqual(seen, list(range(1, 98)))
        for part in passages(self.group, person="P3", limit=30)["passages"]:
            self.assertIn("P3", {line["who"] for line in part["lines"]})
        for kw in ({"after": -1}, {"after": 99}, {"person": "P9"}, {"limit": 0}, {"limit": 31}):
            with self.assertRaises(InputError):
                passages(tx, **kw)

    def test_cli_date_binding_and_failure(self):
        work = self.tmp / "work"
        cfg = work / "book.json"
        data = run(
            "prepare", self.source, "-o", work, "--since", "2024-01-01", "--until", "2024-12-31"
        )
        self.assertEqual(data["years"], ["2024"])
        for action in ("read", "scenes"):
            result = run(action, self.source, "--config", cfg, "--show-text")
            parts = result if action == "scenes" else result["passages"]
            self.assertTrue(parts)
            self.assertTrue(
                all(m["time"].startswith("2024") for part in parts for m in part["lines"])
            )
            run(action, self.source, "--config", cfg, "--since", "2023-01-01", error=True)
            run(action, SAMPLES / "group.jsonl", "--config", cfg, error=True)
        run("scenes", self.source, "--config", cfg, "--at", 1, "--show-text", error=True)
        run(
            "build",
            self.source,
            "--config",
            cfg,
            "--mode",
            "couple",
            "-o",
            self.tmp / "out",
            error=True,
        )
        run("verify", self.source, "--config", cfg, "--strict", error=True)
        self.assertFalse((self.tmp / "out").exists())
        reviewed = SAMPLES / "couple.book.json"
        self.assertNotIn("review", run("verify", self.source, "--config", reviewed))
        proof = run("verify", self.source, "--config", reviewed, "--show-text")["review"]
        self.assertEqual(proof[0]["evidence"][0]["text"], self.tx.messages[0].text)
        self.assertEqual(
            run("build", self.source, "--config", cfg, "-o", self.tmp / "stats")["messages"],
            data["messages"],
        )
        self.assertNotIn(
            'id="year"', (self.tmp / "stats" / "index.html").read_text(encoding="utf-8")
        )

    def test_non_executable_reader(self):
        payload = '</script><img src="https://example.invalid/x" onerror="bad()"><iframe>\\n&'
        tx = normalize([Record(parse_time(1700000000), "sensitive-account", payload)])
        cfg = edition_draft(tx)
        cfg.update(title=payload, aliases={"P1": "<iframe>"}, terms=["</script>"])
        cfg["readings"] = [{"title": "</style>", "body": payload, "lines": [1], "quotes": [1]}]
        dest = self.tmp / "output"
        compose(tx, dest, config=cfg, include_quotes=True, strict=True)
        html = (dest / "index.html").read_text(encoding="utf-8")
        for forbidden in ("<iframe", "<img", "sensitive-account", tx.digest, "file://"):
            self.assertNotIn(forbidden, html)
        self.assertIn("&lt;img", html)
        self.assertEqual(html.count("</script>"), 1)
        script = re.search("<script>(.*?)</script>", html, re.S).group(1)
        digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
        self.assertIn(f"script-src 'sha256-{digest}'", html)
        self.assertIn("default-src 'none'", html)
        self.assertNotIn("<img", (dest / "report.md").read_text(encoding="utf-8"))
        for path in (dest / "figures").glob("*.svg"):
            ElementTree.parse(path)

    def test_years_recompute_instead_of_double_counting(self):
        tx = normalize(
            [
                Record(parse_time("2024-12-31 23:58"), "a", "一", "aa"),
                Record(parse_time("2025-01-01 00:03"), "b", "二", "bb", "aa"),
            ]
        )
        book = resolve(tx, edition_draft(tx))
        scopes = _scopes(tx, book, analyze(tx))
        self.assertEqual(scopes["all"]["summary"]["quotes"], 1)
        self.assertEqual(scopes["2025"]["summary"]["quotes"], 0)
        self.assertEqual(scopes["2025"]["summary"]["outside_quotes"], 1)
        self.assertEqual(list(scopes["2025"]["people"]), ["P2"])
        self.assertEqual(scopes["2025"], analyze(tx, since="2025-01-01"))
        for s in scopes.values():
            self.assertEqual(len(captions(s, book.notes.aliases)), 9)
            self.assertEqual(len(observations(s)), 9)

    def test_long_calendar_and_failure_is_atomic(self):
        tx = normalize(Record(parse_time(f"{y}-01-01 00:01"), "a", "甲") for y in (2015, 2025))
        cfg = edition_draft(tx)
        book = resolve(tx, cfg)
        s = analyze(tx)
        pages = list(_html_pages(book, s, figures(s)))
        self.assertEqual(len(pages), 9)
        self.assertIn("每月的文字", pages[0])
        self.assertNotIn("每天说了多少话", pages[0])
        with (
            patch("chat_yearbook.album.render_album", side_effect=InputError("不可用")),
            self.assertRaises(InputError),
        ):
            compose(tx, self.tmp / "new", config=cfg, album=True)
        self.assertFalse((self.tmp / "new").exists())
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_showcase_and_rerun(self):
        dest = self.tmp / "books"
        results = showcase(dest)
        self.assertEqual(results, showcase(dest))
        for key, n in zip(("couple", "friendship", "group"), (6, 6, 14)):
            self.assertEqual(results[key]["pieces"], n)
            self.assertEqual(results[key]["warnings"], [])
            page = (dest / key / "index.html").read_text(encoding="utf-8")
            self.assertEqual(page.count("<article "), n)
            self.assertEqual(page.count("<figure "), 9)
            self.assertEqual(len(list((dest / key / "figures").glob("*.svg"))), 9)
        changed = copy.deepcopy(self.cfg)
        changed["title"] = "另一版"
        with self.assertRaises(InputError):
            compose(self.tx, dest / "couple", config=changed)
