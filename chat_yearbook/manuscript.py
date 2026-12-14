"""Resolve the writer's notes against one immutable source before rendering anything."""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations

from .model import InputError, Transcript
from .notes import Notes, _string, draft, validate

MODES = ("couple", "friendship", "group")
KINDS = ("story", "year", "change", "profile", "pair", "moment")
LABELS = {
    "story": "故事",
    "year": "年记",
    "change": "变化",
    "profile": "人物",
    "pair": "两人之间",
    "moment": "一刻",
}


@dataclass(frozen=True)
class Piece:
    kind: str
    people: tuple[str, ...]
    lines: tuple[int, ...]
    quotes: tuple[int, ...]
    title: str = field(repr=False)
    body: str = field(repr=False)
    page: int = 0
    caption: str = field(default="", repr=False)
    beats: tuple[tuple[int, str], ...] = field(default=(), repr=False)


@dataclass(frozen=True)
class Book:
    mode: str
    since: str
    until: str
    notes: Notes = field(repr=False)
    subtitle: str = field(repr=False)
    pieces: tuple[Piece, ...] = field(repr=False)
    exact_terms: tuple[str, ...] = ()


def edition_draft(tx: Transcript, *, mode=None, since="", until=""):
    """An empty, source-bound manuscript. Never infer romance or identities from speech."""
    tx.select(since, until)
    chosen = mode or ("group" if tx.kind == "group" else "friendship")
    if chosen not in MODES or (chosen == "group") != (tx.kind == "group"):
        raise InputError("会话和模板不匹配。群聊请使用 group，双人请使用 couple 或 friendship。")
    result = draft(tx)
    result.update(
        mode=chosen,
        since=since,
        until=until,
        subtitle="",
        exact_terms=[],
        title="围坐的日子" if chosen == "group" else "一来一往",
    )
    return result


def _speakers(value, who):
    if (
        not isinstance(value, list)
        or any(not isinstance(p, str) or p not in who for p in value)
        or len(set(value)) != len(value)
    ):
        raise InputError("people 必须是本段证据中实际发言的、不重复的 P 编号。")
    return tuple(value)


def resolve(tx: Transcript, config: dict) -> Book:
    """Validate source, scope, claims' structure and exact excerpt subset. No inference here."""
    if not isinstance(config, dict):
        raise InputError("书稿需要一个 JSON 对象。")
    since, until = config.get("since", ""), config.get("until", "")
    if not isinstance(since, str) or not isinstance(until, str):
        raise InputError("书稿日期必须为字符串。")
    template = edition_draft(tx, mode=config.get("mode"), since=since, until=until)
    if set(config) - set(template) or ("mode" in config and config["mode"] != template["mode"]):
        raise InputError("书稿中有未知字段或无效的 mode。")
    subtitle = config.get("subtitle", "")
    if subtitle != "":
        _string(subtitle, 180)
    readings = config.get("readings", [])
    if not isinstance(readings, list):
        raise InputError("readings 需要一个数组。")
    basic = {k: v for k, v in config.items() if k in {"title", "terms", "aliases", "source_sha256"}}
    basic["readings"] = []
    for row in readings:
        if not isinstance(row, dict) or set(row) - {
            "kind",
            "people",
            "title",
            "body",
            "lines",
            "quotes",
            "plate",
            "beats",
        }:
            raise InputError(
                "解读仅支持 kind、title、body、people、lines、quotes、beats 和 plate。"
            )
        basic["readings"].append({k: v for k, v in row.items() if k in {"title", "body", "lines"}})
    notes = validate(tx, basic, since=since, until=until, _limit=48)
    exact = config.get("exact_terms", [])
    if (
        not isinstance(exact, list)
        or any(t not in notes.terms for t in exact)
        or len(set(exact)) != len(exact)
    ):
        raise InputError("exact_terms 须为 terms 的无重复子集。")
    pages = set()
    pieces = []
    seen = set()
    for i, (raw, note) in enumerate(zip(readings, notes.readings), 1):
        kind = raw.get("kind", "story")
        if kind not in KINDS:
            raise InputError(f"第 {i} 篇的 kind 无效。")
        originals = [tx.messages[j - 1] for j in note.lines]
        people = _speakers(raw.get("people", []), {m.who for m in originals})
        years = {m.at.year for m in originals}
        if kind == "year" and len(years) != 1:
            raise InputError(f"第 {i} 篇年记的证据必须在同一年。")
        if kind == "change" and len({m.day for m in originals}) < 2:
            raise InputError(f"第 {i} 篇变化需要至少两天的证据。")
        if kind == "profile" and len(people) != 1:
            raise InputError(f"第 {i} 篇人物小传需要一位有发言的成员。")
        if kind == "pair" and len(people) != 2:
            raise InputError(f"第 {i} 篇两人故事需要两位都有发言的成员。")
        quotes = raw.get("quotes", () if "mode" in config else note.lines)
        if (
            ("quotes" in raw and not isinstance(quotes, list))
            or any(type(n) is not int or n not in note.lines for n in quotes)
            or list(quotes) != sorted(set(quotes))
        ):
            raise InputError(f"第 {i} 篇 quotes 须为 lines 的递增无重复子集。")
        identity = (note.title, note.lines)
        if identity in seen:
            raise InputError(f"第 {i} 篇与已有标题及证据重复。")
        seen.add(identity)
        beats = raw.get("beats", [])
        if not isinstance(beats, list) or len(beats) > 8:
            raise InputError(f"第 {i} 篇 beats 需要一个数组，最多 8 个场景。")
        stages = []
        for beat in beats:
            if (
                not isinstance(beat, dict)
                or set(beat) != {"at", "body"}
                or type(beat["at"]) is not int
                or beat["at"] not in note.lines
                or (stages and beat["at"] <= stages[-1][0])
            ):
                raise InputError(f"第 {i} 篇每个场景需要递增的证据位置 at 和正文 body。")
            stages.append((beat["at"], _string(beat["body"], 400)))
        page, caption = 0, ""
        if "plate" in raw:
            card = raw["plate"]
            if (
                not isinstance(card, dict)
                or set(card) != {"page", "caption"}
                or type(card["page"]) is not int
                or not 1 <= card["page"] <= 9
                or card["page"] in pages
            ):
                raise InputError(
                    f"第 {i} 篇 plate 需要一个未用过的 1 至 9 页码 page 和短文 caption。"
                )
            page = card["page"]
            caption = _string(card["caption"], 72)
            pages.add(page)
        pieces.append(
            Piece(
                kind,
                people,
                note.lines,
                tuple(quotes),
                note.title,
                note.body,
                page,
                caption,
                tuple(stages),
            )
        )
    return Book(template["mode"], since, until, notes, subtitle, tuple(pieces), tuple(exact))


def coverage(tx: Transcript, book: Book, *, strict=False):
    """Expose coverage gaps to writers without printing any private prose or quotes."""
    items = tx.select(book.since, book.until)
    years = sorted({m.at.year for m in items})
    speakers = set(m.who for m in items)
    evidence = {p for piece in book.pieces for p in piece.lines}
    quoted = {p for piece in book.pieces for p in piece.quotes}
    covered = {tx.messages[n - 1].at.year for n in evidence}
    profiled = {p for piece in book.pieces if piece.kind == "profile" for p in piece.people}
    pairs = {frozenset(piece.people) for piece in book.pieces if piece.kind == "pair"}
    linked_pairs = set()
    for piece in book.pieces:
        if piece.kind != "pair":
            continue
        for pos in piece.lines:
            message = tx.messages[pos - 1]
            if message.target in piece.lines:
                original = tx.messages[message.target - 1]
                if set(piece.people) == {message.who, original.who}:
                    linked_pairs.add(frozenset(piece.people))
    issues = []
    if not book.pieces:
        issues.append("没有人工或智能体撰写的篇章，当前只会生成统计版。")
    if len(covered) < len(years):
        issues.append("部分年份尚无证据。")
    if len(speakers) > 1 and len({tx.messages[n - 1].who for n in evidence}) < 2:
        issues.append("证据尚未覆盖两位不同的发言人。")
    if book.mode == "group":
        if len(speakers) >= 2 and not pairs:
            issues.append("还没有两人之间的篇章。")
        if not profiled:
            issues.append("还没有成员小传。")
    elif len({m.day for m in items}) >= 2 and not any(p.kind == "change" for p in book.pieces):
        issues.append("尚无跨日期的变化篇章。")
    if issues and strict:
        raise InputError("严格复核未通过。" + " ".join(issues))
    return {
        "mode": book.mode,
        "pieces": len(book.pieces),
        "scene_paragraphs": sum(len(p.beats) for p in book.pieces),
        "story_pages": sorted(piece.page for piece in book.pieces if piece.page),
        "year_pieces": {
            str(y): sum(
                piece.kind == "year" and tx.messages[piece.lines[0] - 1].at.year == y
                for piece in book.pieces
            )
            for y in years
        },
        "cross_year_pieces": [
            i
            for i, piece in enumerate(book.pieces, 1)
            if len({tx.messages[j - 1].at.year for j in piece.lines}) > 1
        ],
        "single_day_portraits": [
            i
            for i, piece in enumerate(book.pieces, 1)
            if piece.kind == "profile"
            and len(
                {
                    tx.messages[j - 1].day
                    for j in piece.lines
                    if tx.messages[j - 1].who in piece.people
                }
            )
            == 1
        ],
        "unwritten_pairs": [
            list(pair)
            for pair in combinations(sorted(profiled, key=lambda p: int(p[1:])), 2)
            if frozenset(pair) not in pairs
        ]
        if len(profiled) <= 16
        else None,
        "evidence": len(evidence),
        "selected_quotes": len(quoted),
        "years_with_evidence": sorted(covered),
        "missing_years": sorted(set(years) - covered),
        "portraits": len(profiled),
        "pairs": len(pairs),
        "pairs_with_replies": len(linked_pairs),
        "pairs_without_replies": sorted(sorted(pair) for pair in pairs - linked_pairs),
        "unprofiled": sorted(speakers - profiled, key=lambda p: int(p[1:]))
        if book.mode == "group"
        else [],
        "warnings": issues,
    }


def proofread(tx: Transcript, book: Book):
    """Optional side-by-side review. Return only cited lines, never entire conversations."""
    for index, piece in enumerate(book.pieces, 1):
        lines = []
        for n in piece.lines:
            m = tx.messages[n - 1]
            row = {
                "pos": n,
                "who": m.who,
                "time": m.at.isoformat(),
                "text": m.text,
                "selected": n in piece.quotes,
            }
            if m.target and m.target in piece.lines:
                row["target"] = m.target
            lines.append(row)
        yield {
            "number": index,
            "kind": piece.kind,
            "people": piece.people,
            "title": piece.title,
            "body": piece.body,
            "beats": [{"at": k, "body": v} for k, v in piece.beats],
            "plate": {"page": piece.page, "caption": piece.caption} if piece.page else None,
            "evidence": lines,
        }
