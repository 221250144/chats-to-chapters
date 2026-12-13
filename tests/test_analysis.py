import json
import os
import random
import unittest
from pathlib import Path

from chat_yearbook import InputError, Record, analyze, find_scenes, load, normalize, parse_time

SAMPLES = Path(__file__).resolve().parents[1] / "chat_yearbook" / "samples"


def history():
    return normalize(
        [
            Record(parse_time("2023-12-31 23:59:00"), "apple", "HELLO", "a"),
            Record(parse_time("2024-01-01 00:00:00"), "berry", "hello", "b", "a"),
            Record(parse_time("2024-01-01 00:00:04"), "berry", " hello Hello", "c", "b"),
            Record(parse_time("2024-01-01 00:00:10"), "apple", "hello hello", "d", "c"),
            Record(parse_time("2024-01-01 00:30:10"), "berry", "hello", "e"),
            Record(parse_time("2024-01-01 00:30:10"), "citrus", "🌸", "f", "g"),
            Record(parse_time("2024-01-03 00:30:10"), "citrus", "no", "g"),
        ]
    )


class Metrics(unittest.TestCase):
    def test_boundaries_and_counts(self):
        d = analyze(history(), terms=["heLLo", "absent"])
        self.assertEqual(
            d["summary"],
            {
                "messages": 7,
                "speakers": 3,
                "days": 3,
                "shared_days": 1,
                "longest_streak": 2,
                "sessions": 4,
                "quotes": 2,
                "self_quotes": 1,
                "outside_quotes": 0,
            },
        )
        self.assertEqual(d["years"]["2024"]["terms"], {"heLLo": {"P2": 3, "P1": 1}})
        self.assertEqual(d["people"]["P1"]["characters"], 15)
        self.assertEqual(d["people"]["P1"]["echoes"], 1)
        self.assertEqual(d["people"]["P2"]["echoes"], 0)
        self.assertEqual(d["people"]["P1"]["median_gap_seconds"], 6)
        self.assertIsNone(d["people"]["P2"]["median_gap_seconds"])
        self.assertEqual(d["people"]["P3"]["median_gap_seconds"], 0)
        self.assertEqual(d["weekdays"], [5, 0, 1, 0, 0, 0, 1])
        self.assertEqual(d["hours"][0], 6)
        self.assertEqual(d["days"]["2024-01-01"]["last"], "P3")
        self.assertEqual(d, json.loads(json.dumps(d)))

    def test_date_filter_preserves_labels_and_positions(self):
        tx = history()
        d = analyze(tx, since="2024-01-01", until="2024-01-01")
        self.assertEqual(d["summary"]["messages"], 5)
        self.assertEqual(d["summary"]["outside_quotes"], 1)
        self.assertEqual(
            d["edges"], [{"from": "P1", "to": "P2", "quotes": 1, "years": {"2024": 1}}]
        )
        self.assertEqual(list(analyze(tx, since="2024-01-03")["people"]), ["P3"])
        for bad in [
            {"since": "2024-01-03", "until": "2023-12-31"},
            {"since": "2024-02-31"},
            {"since": "20240101"},
            {"until": "2022-01-01"},
            {"terms": ["a", "A"]},
            {"terms": "abc"},
        ]:
            with self.assertRaises(InputError):
                analyze(tx, **bad)

    def test_synthetic_reference(self):
        duo = analyze(load(SAMPLES / "duo.jsonl"))
        self.assertEqual(duo["summary"]["messages"], 53)
        self.assertEqual(duo["summary"]["quotes"], 14)
        self.assertEqual(duo["people"]["P1"]["first"], 8)
        self.assertEqual(duo["people"]["P2"]["last"], 9)
        self.assertEqual([m["messages"] for m in duo["years"].values()], [17, 18, 18])
        group = analyze(load(SAMPLES / "group.jsonl"))
        self.assertEqual(group["summary"]["messages"], 60)
        self.assertEqual(group["summary"]["quotes"], 31)
        self.assertEqual(group["summary"]["sessions"], 13)
        self.assertEqual(
            group["edges"][:2],
            [
                {"from": "P2", "to": "P3", "quotes": 5, "years": {"2024": 2, "2025": 3}},
                {"from": "P3", "to": "P2", "quotes": 5, "years": {"2023": 3, "2024": 1, "2025": 1}},
            ],
        )

    def test_invariants_randomized(self):
        randomizer = random.Random(15)
        rows = []
        for i in range(260):
            pos = str(i)
            dt = parse_time(1700000000 + randomizer.randrange(1000000))
            rows.append(
                Record(
                    dt, str(randomizer.randrange(19)), "word", pos, str(randomizer.randrange(i + 1))
                )
            )
        tx = normalize(rows)
        result = analyze(tx, terms=["word"])
        for k in ("days", "months", "years", "people"):
            self.assertEqual(sum(v["messages"] for v in result[k].values()), len(rows))
        for k in ("first", "last"):
            self.assertEqual(
                sum(v[k] for v in result["people"].values()), result["summary"]["days"]
            )
        for k in ("quotes_sent", "quotes_received"):
            self.assertEqual(
                sum(v[k] for v in result["people"].values()), result["summary"]["quotes"]
            )
        self.assertEqual(sum(result["hours"]), sum(result["weekdays"]))
        for bucket in result["months"].values():
            self.assertEqual(bucket["by"], bucket["terms"]["word"])


class Passages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tx = load(SAMPLES / "group.jsonl")

    def test_pair_and_quote(self):
        scenes = find_scenes(self.tx, quoted=True, pair=("P2", "P3"), one_per_year=True)
        self.assertEqual([s.lines[0].at.year for s in scenes], [2023, 2024, 2025])
        self.assertIn((45, 44), scenes[-1].links)
        self.assertNotIn("lines", scenes[-1].as_dict())
        self.assertEqual(scenes[-1].as_dict(show_text=True)["lines"][0]["pos"], 42)
        self.assertNotIn("交换栏", repr(scenes[-1]))
        self.assertFalse(find_scenes(history(), pair=("P1", "P3"), quoted=True))

    def test_lookup(self):
        self.assertEqual(find_scenes(self.tx, at=55)[0].lines[0].pos, 53)
        matches = find_scenes(self.tx, query="交接表", limit=2)
        self.assertEqual(len(matches), 2)
        self.assertGreaterEqual(matches[0].score, matches[1].score)
        self.assertTrue(any("交接表" in m.text for m in matches[0].lines))
        self.assertFalse(find_scenes(self.tx, query="zzxy"))
        neighbors = find_scenes(self.tx, similar=53)
        self.assertTrue(neighbors)
        self.assertTrue(all(53 not in [m.pos for m in s.lines] for s in neighbors))
        self.assertEqual(find_scenes(history(), at=2, since="2024-01-01")[0].links, ((4, 3),))

    def test_chunk_limits_and_remote_quote(self):
        tx = normalize(
            Record(
                parse_time(100 + i),
                "a" if i < 24 else "b",
                "同一句",
                str(i),
                "0" if i == 24 else "",
            )
            for i in range(25)
        )
        self.assertEqual(len(find_scenes(tx)), 2)
        linked = find_scenes(tx, quoted=True, pair=("P1", "P2"))
        self.assertEqual(linked[0].links, ((25, 1),))
        self.assertEqual(len(linked[0].lines), 1)

    def test_invalid_search(self):
        for bad in [
            {"at": 0},
            {"at": True},
            {"pair": ["P1", "P1"]},
            {"pair": ["P1", "P99"]},
            {"limit": -1},
            {"query": "!!"},
            {"at": 1, "query": "a"},
            {"query": " "},
            {"similar": 1, "since": "2025-01-01"},
            {"model_dir": "."},
            {"model_dir": SAMPLES, "query": "test"},
        ]:
            with self.assertRaises(InputError):
                find_scenes(self.tx, **bad)

    @unittest.skipUnless(os.environ.get("YEARBOOK_TEST_MODEL"), "optional local ONNX model")
    def test_model(self):
        scenes = find_scenes(
            self.tx, query="核对书的数量，有人漏填表格", model_dir=os.environ["YEARBOOK_TEST_MODEL"]
        )
        self.assertTrue(scenes)
        self.assertTrue(all(0 < s.score <= 1.001 for s in scenes))
        self.assertEqual([s.score for s in scenes], sorted((s.score for s in scenes), reverse=True))
