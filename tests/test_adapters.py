import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from chat_yearbook import InputError, Record, load, normalize, parse_time


class Imports(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.row = {"time": "2024-08-12T00:00", "sender": "x", "text": "left"}

    def read(self, data, suffix=".json", fmt="auto"):
        path = self.home / ("input" + suffix)
        if isinstance(data, list) and suffix in (".jsonl", ".ndjson"):
            data = "\n".join(json.dumps(t) for t in data)
        if not isinstance(data, str):
            data = json.dumps(data)
        path.write_bytes(data.encode())
        return load(path, fmt=fmt)

    def test_formats_agree(self):
        sources = [
            self.read([self.row]),
            self.read([self.row], ".ndjson"),
            self.read("\ufefftime,sender,text\r\n2024-08-12T00:00,x,left\r\n", ".csv"),
            self.read(json.dumps(self.row), ".dat", "jsonl"),
        ]
        self.assertEqual(1, len({tx.digest for tx in sources}))
        self.assertEqual(sources[0].messages[0].who, "P1")

    def test_csv_quotes_commas_and_multiline(self):
        tx = self.read('sender,time,text\nx,1700000000,"x,y\n""yes"""\n', ".csv")
        self.assertEqual(tx.messages[0].text, 'x,y\n"yes"')

    def test_bad_files(self):
        cases = [
            (".csv", "time,sender,sender,text\n0,x,y,z"),
            (".csv", "time,sender,text\n0,x,y,z"),
            (".csv", "time,sender,text,id\n0,x,y"),
            (".csv", 'time,sender,text\n0,x,"broken'),
            (".json", "{}"),
            (".json", "[1]"),
            (".jsonl", "[]\n"),
            (".jsonl", '{"time":0,"sender":"a","text":"one","text":"two"}'),
            (".jsonl", "bad line"),
            (".unknown", [self.row]),
            (".json", [{"time": 0, "text": "x"}]),
            (".json", [{**self.row, "sender": True}]),
            (".json", [{**self.row, "sender": " "}]),
            (".json", [{**self.row, "type": 1}]),
            (".json", [{**self.row, "export_schema": "new-schema"}]),
            (".json", [{**self.row, "text": None}]),
            (".json", [{**self.row, "flags": []}]),
            (".json", [{**self.row, "flags": {"system": "unknown"}}]),
            (".json", [{**self.row, "quoted_text": [{}, {}]}]),
            (".jsonl", [{**self.row, "_type": "message"}]),
            (".json", [{**self.row, "conversation_type": 0}]),
        ]
        for index, (suffix, case) in enumerate(cases):
            with self.subTest(index=index), self.assertRaises(InputError):
                self.read(case, suffix)
        broken = self.home / "bad.json"
        broken.write_bytes(b"\x80not utf8")
        with self.assertRaises(InputError):
            load(broken)

    def test_scope_and_duo_check(self):
        for field in (
            "conversation",
            "conversation_id",
            "room",
            "account_id",
            "platform",
            "conversationId",
        ):
            with self.subTest(field=field), self.assertRaises(InputError):
                self.read([{**self.row, field: "a"}, {**self.row, field: "b", "system": True}])
        with self.assertRaises(InputError):
            self.read([{**self.row, "conversation_type": 1, "sender": p} for p in "abc"])
        tx = self.read([{**self.row, "conversation_type": 2}])
        self.assertEqual(tx.kind, "group")

    def test_qq_text(self):
        base = {
            "platform": "qq",
            "export_schema": "qq-text-v2",
            "conversation_type": 1,
            "conversation_id": "room-A",
            "timestamp": "2024-08-12T09:15:01+08:00",
            "sender": {"uid": "alpha", "uin": "x"},
            "message_id": "m1",
            "text": "一",
        }
        response = {
            **base,
            "message_id": "m2",
            "sender": {"uid": "beta", "uin": "y"},
            "quoted_text": [{"messageId": "m1", "senderUin": "x", "content": "不复制的引文"}],
            "forwarded_text": [{"messages": [{"text": "不统计的转发"}]}],
            "text": "二",
        }
        tx = self.read([base, response, {**response, "message_id": "m3", "text": ""}], ".jsonl")
        self.assertEqual([m.text for m in tx.messages], ["一", "二"])
        self.assertEqual(tx.messages[1].target, 1)
        self.assertEqual(tx.skipped, 1)
        response["quoted_text"][0]["senderUin"] = "other"
        self.assertEqual(self.read([base, response]).unmatched, 1)

    def test_qce(self):
        row = {
            "id": "a",
            "sender": {"uid": "q1", "uin": "x"},
            "timestamp": 1700000000000,
            "content": {"elements": [{"type": "text", "data": {"text": "hi"}}]},
        }
        reply = {
            "id": "b",
            "sender": {"uid": "q2"},
            "timestamp": 1700000000123,
            "content": {
                "elements": [
                    {
                        "type": "reply",
                        "data": {"messageId": "a", "senderUin": "x", "content": "other"},
                    },
                    {"type": "at", "data": {"name": "青"}},
                    {"type": "text", "data": {"text": "收到"}},
                    {"type": "forward", "data": {"messages": [row]}},
                ]
            },
        }
        doc = {
            "chatInfo": {"type": "group", "peerUid": "g"},
            "messages": [
                row,
                reply,
                {**row, "recalled": True},
                {**row, "system": True},
                {**row, "content": {"elements": [{"type": "image"}]}},
            ],
        }
        tx = self.read(doc)
        self.assertEqual(tx.kind, "group")
        self.assertEqual(tx.skipped, 3)
        self.assertEqual(tx.messages[-1].text, "@青收到")
        self.assertEqual(tx.messages[-1].target, 1)
        self.assertEqual(tx.messages[-1].at.microsecond, 123000)
        self.assertEqual(tx, self.read(doc, ".any", "qce"))
        row["timestamp"] = 1700000000
        with self.assertRaises(InputError):
            self.read(doc)

    def test_chatlab(self):
        header = {"chatlab": {"version": "0.0.2"}, "meta": {"type": "group", "platform": "qq"}}
        a = {
            "timestamp": 1700000000,
            "sender": "u1",
            "content": "hello",
            "type": 0,
            "platformMessageId": "a",
        }
        b = {
            **a,
            "sender": "u2",
            "content": "hi",
            "replyToMessageId": "a",
            "platformMessageId": "b",
        }
        items = [a, {**a, "type": 1}, b]
        tx = self.read({**header, "messages": items})
        rows = [
            {**header, "_type": "header"},
            {"_type": "member"},
            *[{**m, "_type": "message"} for m in items],
        ]
        self.assertEqual(tx, self.read(rows, ".jsonl"))
        self.assertEqual(tx.kind, "group")
        self.assertEqual(tx.skipped, 1)
        self.assertEqual(tx.messages[1].target, 1)
        for broken in [
            rows + rows,
            rows[1:],
            [{**rows[0], "chatlab": {"version": "0"}}, *rows[1:]],
        ]:
            with self.assertRaises(InputError):
                self.read(broken, ".jsonl")
        with self.assertRaises(InputError):
            self.read({**header, "messages": [{**a, "timestamp": 1700000000000}]})


class Normalization(unittest.TestCase):
    def test_time(self):
        self.assertEqual(parse_time("2024-08-12 00:00"), parse_time("2024-08-11T16:00:00Z"))
        self.assertEqual(parse_time("2024-08-12 09:15:01.2").microsecond, 200000)
        self.assertEqual(parse_time("1700000000123").microsecond, 123000)
        self.assertEqual(parse_time(1700000000), parse_time(1700000000000))
        for bad in [
            False,
            "1700.2",
            1.23,
            -1,
            "2024-02-30 10:00",
            "2025-01-01",
            "2001-01-01T00:00+14:30",
            10**50,
        ]:
            with self.subTest(bad=bad), self.assertRaises(InputError):
                parse_time(bad)

    def test_order_duplicates_and_forward_references(self):
        a = Record(parse_time(100), "alpha", "one", "first", "second")
        b = Record(parse_time(101), "beta", "two", "second", "first")
        c = Record(parse_time(101), "alpha", "one")
        tx = normalize([b, a, a, c, c])
        self.assertEqual([m.who for m in tx.messages], ["P1", "P2", "P1", "P1"])
        self.assertEqual([m.target for m in tx.messages], [None, 1, None, None])
        self.assertEqual(tx.unmatched, 1)
        self.assertEqual(tx.duplicates, 1)
        self.assertNotIn("alpha", repr(a))
        self.assertNotIn("two", repr(tx.messages[1]))
        with self.assertRaises(InputError):
            normalize([a, Record(a.at, "other", "conflict", "first")])

    def test_invalid_records(self):
        dt = parse_time(123)
        for bad in [
            [],
            [None],
            [Record(dt, "p", " ")],
            [Record(datetime(2024, 1, 1), "p", "x")],
            [Record(dt, "p", "x", kind="other")],
            [Record(dt, "p", "x", room="a"), Record(dt, "p", "y", room="b")],
        ]:
            with self.assertRaises(InputError):
                normalize(bad)
        a = Record(parse_time("2024-01-01 01:00"), "p", "x")
        self.assertEqual(normalize([a], zone=timezone.utc).messages[0].day, "2023-12-31")
