"""Regression cases for date-scoped data, multi-scene stories and private output."""

import json
import tempfile
import unittest
from pathlib import Path
from xml.etree.ElementTree import fromstring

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
    resolve,
)
from chat_yearbook.album import _html_pages
from chat_yearbook.analysis import _aggregate
from chat_yearbook.commands import SAMPLES
from chat_yearbook.insights import captions
from chat_yearbook.manuscript import term_audit
from chat_yearbook.plates import _balance, _share, select_plates
from chat_yearbook.research import leads, passages

FIXTURES = Path(__file__).resolve().parents[1] / "chat_yearbook" / "samples"


def story(mode):
    source, notes = SAMPLES[mode]
    tx = load(FIXTURES / source)
    cfg = load_config(FIXTURES / notes)
    return tx, cfg


def collection(tx, cfg):
    book = resolve(tx, cfg)
    selected = tx.select(book.since, book.until)
    stats = _aggregate(tx, selected, book.notes.terms, book.exact_terms)
    return select_plates(stats, selected, book)


class StoryPlates(unittest.TestCase):
    def setUp(self):
        self.tx = normalize(
            [
                Record(parse_time("2023-12-31 23:50"), "left-secret", "出发啦★", "m1"),
                Record(parse_time("2023-12-31 23:51"), "right-secret", "等一下", "m2"),
                Record(parse_time("2024-01-01 00:02"), "right-secret", "★", "m3", "m1"),
                Record(parse_time("2024-01-01 00:03"), "left-secret", "好的", "m4"),
                Record(parse_time("2024-04-01 04:03"), "right-secret", "  ★  ", "m5"),
                Record(parse_time("2024-04-01 04:03"), "left-secret", "★", "m6"),
            ]
        )
        self.base = edition_draft(self.tx, mode="couple")
        self.base.update(terms=["★"], exact_terms=["★"], aliases={"P1": "蓝", "P2": "红"})

    def test_ties_and_fixed_alias_color(self):
        tx = normalize(self.as_records(self.tx.messages[:4]))
        data = analyze(tx)
        self.assertIn("蓝、红 各收尾 1 次", captions(data, self.base["aliases"])[4][2])
        plates = collection(self.tx, dict(self.base, since="2024-01-01"))
        self.assertIn("蓝 收尾 2 天", plates[3].note)
        self.assertIn(">蓝</text>", plates[3].svg.split(">红</text>")[0])

    @staticmethod
    def as_records(items):
        return [Record(m.at, m.who, m.text) for m in items]

    def test_filtered_word_occurrences_stay_local(self):
        rows = [
            "面包",
            "小面包",
            "面包和面",
            "面面包",
            "面包店",
            " 面 ",
            "A PEN",
            "a Pen and pen",
            "面包店",
            "别的词",
        ]
        tx = normalize(
            Record(parse_time(1700000000 + i * 32 * 86400), str(i % 2), word)
            for i, word in enumerate(rows)
        )
        cfg = dict(edition_draft(tx), terms=["面", "面包", "pen"])
        original = resolve(tx, cfg)
        self.assertEqual(term_audit(tx.messages, original)[0]["only_within"], {2: 4})
        cfg["term_exclusions"] = {"面": ["面包"], "pen": ["A PeN"]}
        book = resolve(tx, cfg)
        audit = term_audit(tx.messages, book)
        self.assertEqual([r["hits"] for r in audit], [3, 6, 1])
        self.assertEqual(audit[0]["skipped"], 4)
        stats = _aggregate(
            tx, tx.messages, book.notes.terms, book.exact_terms, book.term_exclusions
        )
        self.assertEqual(
            sum(sum(b["terms"].get("面", {}).values()) for b in stats["years"].values()), 3
        )
        self.assertEqual(
            [n for p in passages(tx, book=book, track=1)["passages"] for n in p["matches"]],
            [3, 4, 6],
        )
        self.assertEqual(
            [
                n
                for p in passages(tx, book=book, track=1, person="P1")["passages"]
                for n in p["matches"]
            ],
            [3],
        )
        with tempfile.TemporaryDirectory() as d:
            compose(tx, Path(d) / "ok", config=cfg)
            publication = (Path(d) / "ok/index.html").read_text(encoding="utf-8")
            self.assertNotIn("A PeN", publication)
            self.assertNotIn("面包店", publication)
            self.assertIn("已排除易混用法", publication)
        for bad in (
            None,
            [],
            {"o": []},
            {"面": ["面"]},
            {"面": [1]},
            {"面": "面包"},
            {"面": ["包"]},
            {"面": ["面包"] * 25},
        ):
            with self.subTest(bad=bad), self.assertRaises(InputError):
                resolve(tx, dict(cfg, term_exclusions=bad))
        with self.assertRaises(InputError):
            resolve(tx, dict(cfg, exact_terms=["面"]))
        with self.assertRaises(InputError):
            passages(self.tx, book=book, track=1)

    def test_month_picks_context_and_exact_intervals(self):
        rows = [
            Record(parse_time(1700000000 + i * 41), str(i % 3), f"PRIVATE{i}", str(i))
            for i in range(101)
        ]
        tx = normalize(rows)
        monthly = leads(tx, clusters=0)["months"]
        self.assertNotIn("PRIVATE", str(monthly))
        starts = [r["start"] for group in monthly.values() for r in group.values()]
        self.assertEqual(len(starts), len(set(starts)))
        self.assertTrue(1 <= len(starts) <= 6)
        context = passages(tx, positions=[26, 25, 25], context=True)
        self.assertEqual([p["start"] for p in context["passages"]], [1, 25, 49])
        self.assertEqual(
            context["intervals"], [dict(before=25, after=26, seconds=41.0, calendar_days=0)]
        )
        self.assertNotIn("PRIVATE", str(context))
        with self.assertRaises(InputError):
            passages(tx, positions=list(range(1, 12)), context=True)
        days = passages(self.tx, positions=[2, 3])["intervals"][0]
        self.assertEqual((days["seconds"], days["calendar_days"]), (660.0, 1))
        limited = leads(self.tx, since="2024-01-01", clusters=0)["months"]
        self.assertFalse(any(k.startswith("2023") for k in limited))
        self.assertTrue(all(not r["earlier"] for picks in limited.values() for r in picks.values()))

    def test_narrow_leads_show_differences_and_preserve_exact_ties(self):
        years = {}
        for year, n in enumerate([4978, 4968, 5007, 4953, 5049, 4996], 2020):
            years[str(year)] = {"messages": 10000, "by": {"P1": n, "P2": 10000 - n}}
        p = _balance({"years": years}, {"P1": "甘蓝", "P2": "青禾"})
        self.assertEqual(p.value, "4 次换边")
        for label in (
            "49.78%",
            "49.68%",
            "50.07%",
            "49.53%",
            "50.49%",
            "49.96%",
            "-44 条",
            "+98 条",
        ):
            self.assertIn(">" + label + "<", p.svg)
        self.assertIn("98 条", p.body)
        self.assertIn("8 条", p.body)
        years["2021"] = {"messages": 200, "by": {"P2": 100, "P1": 100}}
        p = _balance({"years": years}, {"P1": "a", "P2": "b"})
        self.assertIn(">持平<", p.svg)
        self.assertEqual(p.value, "4 次换边")
        self.assertEqual(_share(0.5), "50.0%")
        self.assertEqual(_share(0.500001), "＞50%")
        self.assertEqual(_share(0.499999), "＜50%")

    def test_balance_reports_interior_years_and_consistent_alias_palette(self):
        records = []
        for y, n in enumerate([2, 3, 1, 2], 2020):
            for i in range(4):
                records.append(
                    Record(parse_time(f"{y}-01-01 00:00:0{i}"), "a" if i < n else "b", "msg")
                )
        tx = normalize(records)
        cfg = edition_draft(tx)
        plates = collection(tx, cfg)
        for label in ("2021", "2022", "75.0%", "25.0%", "50.0%"):
            self.assertIn(label, plates[5].body)
        subset = collection(tx, dict(cfg, since="2022-01-01", until="2022-12-31"))
        self.assertLess(subset[1].svg.index(">P1<"), subset[1].svg.index(">P2<"))
        self.assertIn("#326595", subset[1].svg)
        self.assertIn("#b44653", subset[1].svg)

    def test_smart_hour_detail_preserves_hour_total(self):
        for end, unit in ((659, "一分钟"), (734, "两分半"), (3599, "五分钟")):
            tx = normalize(
                [
                    Record(parse_time(1700000000 + i), p, "ok")
                    for i, p in [(0, "a"), (3, "b"), (end, "c"), (3600, "a")]
                ]
            )
            plate = collection(tx, edition_draft(tx))[2]
            self.assertEqual(plate.value, "3 条")
            self.assertIn(unit, plate.svg)
            self.assertEqual(
                sum(
                    int(t.text.split(" · ")[1].split()[0])
                    for t in fromstring(plate.svg).findall(".//{*}rect/{*}title")
                ),
                3,
            )

    def test_directional_evidence(self):
        tx, cfg = story("group")
        book = resolve(tx, cfg)
        report = coverage(tx, book)
        self.assertGreater(report["pairs_with_mutual_replies"], 0)
        self.assertEqual(
            report["pairs_with_mutual_replies"] + len(report["one_way_replies"]),
            report["pairs_with_replies"],
        )
        self.assertEqual(
            report["months_with_messages"],
            report["months_with_evidence"] + len(report["months_without_evidence"]),
        )

    def test_exact_terms_cutoff_and_hour_boundary(self):
        plates = collection(self.tx, self.base)
        self.assertEqual(plates[8].value, "3 条")
        self.assertIn("整条", plates[8].body)
        self.assertEqual(plates[2].value, "1 天")
        self.assertIn("共有 2 天", plates[2].body)
        self.assertIn("不足1秒", plates[6].svg)
        self.assertEqual(collection(self.tx, {**self.base, "exact_terms": []})[8].value, "4 条")
        for bad in [["missing"], [True], ["★", "★"], "★"]:
            with self.assertRaises(InputError):
                resolve(self.tx, dict(self.base, exact_terms=bad))

    def test_no_empty_reply_matrix_and_distinct_modes(self):
        tx = normalize(self.as_records(self.tx.messages))
        for mode in ("couple", "friendship"):
            cfg = dict(edition_draft(tx, mode=mode), terms=["★"])
            plates = collection(tx, cfg)
            self.assertNotIn("谁引用了谁", "".join(p.svg for p in plates))
            self.assertTrue(any(p.key.endswith("switches") for p in plates))
            self.assertEqual(plates[2].key, "03-closing" if mode == "couple" else "03-return")
        for mode in SAMPLES:
            original, cfg = story(mode)
            plates = collection(original, cfg)
            self.assertEqual(len(plates), 9)
            for number, p in enumerate(plates, 1):
                self.assertEqual(p.key[:2], f"{number:02d}")
                fromstring(p.svg)
            self.assertTrue(
                any(
                    p.key.endswith(
                        {"couple": "closing", "friendship": "return", "group": "shared"}[mode]
                    )
                    for p in plates
                )
            )

    def test_multi_actor_and_share_counts(self):
        tx = normalize(
            [
                Record(parse_time(f"2024-01-01 {s}"), person, "短")
                for s, person in [("07:00", "A"), ("07:30", "B"), ("07:59:59", "C"), ("08:00", "D")]
            ]
        )
        plates = collection(tx, edition_draft(tx))
        self.assertEqual(plates[2].value, "3 条")
        self.assertIn("07:00:00", plates[2].body)
        self.assertEqual(plates[5].value, "1 天")
        self.assertNotIn("谁引用了谁", "".join(p.svg for p in plates))
        self.assertIn("P1、P2 各开场 1 次", plates[7].body)

    def test_laugh_marker_threshold_and_absent_class(self):
        rows = [
            Record(
                parse_time(f"2024-01-01 15:00:{i:02d}"), str(i % 2), "哈哈" if i % 4 < 2 else "好"
            )
            for i in range(41)
        ]
        for n, expected in [(12, False), (41, True)]:
            tx = normalize(rows[:n])
            plate = collection(tx, edition_draft(tx, mode="couple"))[7]
            self.assertEqual(plate.key.endswith("-laughter"), expected)
            if expected:
                self.assertEqual(plate.value, "10 次")
                self.assertIn("20 次", plate.body)

    def test_trails_and_batched_read_are_scoped(self):
        index = leads(self.tx, clusters=0)
        self.assertEqual(index["trails"]["later_replies"], [{"before": 1, "after": 3, "days": 1}])
        self.assertEqual(
            index["trails"]["repeated_lines"],
            [{"first": 3, "another_speaker": 6, "last": 6, "count": 3}],
        )
        self.assertEqual(index["trails"]["returns"][0]["empty_days"], 90)
        self.assertEqual(
            leads(self.tx, since="2024-01-01", clusters=0)["trails"]["later_replies"], []
        )
        batch = passages(self.tx, positions=[5, 2, 6, 5])
        self.assertEqual([e["start"] for e in batch["passages"]], [1, 5])
        self.assertIsNone(batch["next_after"])
        self.assertNotIn("★", json.dumps([index, batch], ensure_ascii=False))
        for args in [
            dict(positions=[]),
            dict(positions=[1], after=2),
            dict(positions=[1], person="P1"),
            dict(positions=[2], since="2024-01-01"),
            dict(positions=[1] * 31),
        ]:
            with self.assertRaises(InputError):
                passages(self.tx, **args)

    def test_duets_and_unwritten_pairs(self):
        tx, cfg = story("group")
        data = leads(tx, clusters=0)
        self.assertEqual(len(data["duets"]), 6)
        first = next(d for d in data["duets"] if d["people"] == ["P2", "P3"])
        self.assertEqual([first["a_quotes_b"], first["b_quotes_a"]], [5, 5])
        self.assertGreater(first["together"], 0)
        self.assertTrue(first["first_by_year"])
        cfg["readings"].pop()
        summary = coverage(tx, resolve(tx, cfg))
        self.assertEqual(summary["unwritten_pairs"], [["P3", "P4"]])

    def test_bad_stages_and_plates(self):
        row = dict(title="A", body="B", lines=[1, 2, 4])
        beat = dict(at=1, body="C")
        for props in (
            {"plate": None},
            {"plate": {"page": 0, "caption": "x"}},
            {"plate": {"page": True, "caption": "y"}},
            {"plate": {"page": 1, "caption": "x" * 73}},
            {"beats": [beat, beat]},
            {"beats": [dict(at=3, body="x")]},
            {"beats": [dict(at=2, body="X"), beat]},
            {"beats": [dict(at=True, body="x")]},
            {"beats": [dict(at=1, body="X", quotes=[2])]},
        ):
            with self.subTest(props=props), self.assertRaises(InputError):
                resolve(self.tx, dict(self.base, readings=[{**row, **props}]))
        row["plate"] = {"page": 6, "caption": "solo"}
        with self.assertRaises(InputError):
            resolve(self.tx, dict(self.base, readings=[row, dict(row, title="x")]))
        with tempfile.TemporaryDirectory() as d, self.assertRaises(InputError):
            compose(self.tx, Path(d) / "test", config=self.base, story_album=True)

    def test_story_pages_are_opt_in_and_never_copy_quotes(self):
        text = "图里只允许这段小记"
        row = dict(
            title="配图",
            body="正文专用",
            lines=[1, 2, 3, 4, 5, 6],
            quotes=[1, 2, 3],
            beats=[dict(at=1, body="第一段"), dict(at=3, body="第二段")],
            plate=dict(page=2, caption=text),
        )
        cfg = dict(self.base, readings=[row])
        book = resolve(self.tx, cfg)
        plates = collection(self.tx, cfg)
        plain = "".join(_html_pages(book, analyze(self.tx), plates))
        special = "".join(_html_pages(book, analyze(self.tx), plates, with_stories=True))
        self.assertNotIn(text, plain)
        self.assertEqual(special.count(text), 1)
        for s in (plain, special):
            for private in ["正文专用", "出发啦", "left-secret", "第一段"]:
                self.assertNotIn(private, s)
        with tempfile.TemporaryDirectory() as folder:
            compose(self.tx, Path(folder) / "without", config=cfg)
            compose(self.tx, Path(folder) / "with", config=cfg, include_quotes=True)
            for name in ["index.html", "report.md"]:
                without = (Path(folder) / "without" / name).read_text(encoding="utf-8")
                on = (Path(folder) / "with" / name).read_text(encoding="utf-8")
                self.assertNotIn("出发啦", without)
                self.assertNotIn(text, without)
                self.assertIn("第二段", without)
                self.assertLess(on.index("第一段"), on.index("出发啦"))
                self.assertLess(on.index("等一下"), on.index("第二段"))

    def test_omitted_lines_and_longer_chapter(self):
        tx, cfg = story("couple")
        row = cfg["readings"][0]
        row["lines"] = list(range(1, 46))
        row["quotes"] = [1, 3]
        with tempfile.TemporaryDirectory() as folder:
            compose(tx, Path(folder) / "demo", config=cfg, include_quotes=True)
            self.assertIn(
                "中间有省略", (Path(folder) / "demo/index.html").read_text(encoding="utf-8")
            )
        row["lines"] = list(range(1, 50))
        with self.assertRaises(InputError):
            resolve(tx, cfg)
