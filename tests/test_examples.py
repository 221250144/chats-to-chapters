"""The extensions are executable examples, including their README claims."""

import os
import unittest
from pathlib import Path

from chat_yearbook import InputError, Record, analyze, load, normalize, parse_time
from examples.discover import discover
from examples.extension import pair_by_year, read_pipe

GROUP = Path(__file__).resolve().parents[1] / "chat_yearbook" / "samples" / "group.jsonl"


class Examples(unittest.TestCase):
    def test_new_adapter(self):
        tx = normalize(read_pipe(["1700000000|a|one||a|b\n", "1700000001|b|two|one|收到\n"]))
        self.assertEqual(tx.messages[0].text, "a|b")
        self.assertEqual(tx.messages[1].target, 1)
        with self.assertRaises(InputError):
            normalize(read_pipe(["no delimiter"]))

    def test_pair_statistics(self):
        tx = normalize(read_pipe(["1700000000|a|one||a\n", "1700000001|b|two||b\n"]))
        metrics = analyze(tx)
        self.assertIsNone(list(pair_by_year(metrics, "P1", "P2"))[0]["pair_share_of_all_quotes"])
        with self.assertRaises(InputError):
            list(pair_by_year(metrics, "P1", "P1"))
        rows = list(pair_by_year(analyze(load(GROUP)), "P2", "P3"))
        self.assertEqual([(r["P2→P3"], r["P3→P2"]) for r in rows], [(0, 3), (2, 1), (3, 1)])

    def test_lexical_discovery(self):
        tx = load(GROUP)
        result = discover(tx)
        self.assertEqual(result, discover(tx))
        self.assertEqual(sum(r["passages"] for r in result), 13)
        self.assertEqual([r["start"] for r in result[0]["years"].values()], [15, 28, 53])
        self.assertNotIn("交接表", str(result))
        with self.assertRaises(InputError):
            discover(tx, k=0)

    def test_small_and_identical(self):
        tx = normalize([Record(parse_time(1700000000), "p", "仅一条消息")])
        self.assertEqual(discover(tx), [])
        items = [
            Record(parse_time(1700000000 + i * 90000 + j), "p" + str(j), "重复出现的相同句子")
            for i in range(3)
            for j in range(3)
        ]
        result = discover(normalize(items), k=20)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["passages"], 3)

    @unittest.skipUnless(os.environ.get("YEARBOOK_TEST_MODEL"), "optional local ONNX model")
    def test_model_clusters(self):
        result = discover(load(GROUP), k=3, model_dir=os.environ["YEARBOOK_TEST_MODEL"])
        self.assertTrue(1 <= len(result) <= 3)
        self.assertEqual(sum(r["passages"] for r in result), 13)
