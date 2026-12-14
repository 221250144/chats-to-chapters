"""Find passages for close reading, without automatically labeling relationships."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Optional

from .analysis import starts_session
from .model import InputError, Message, Transcript


@dataclass(frozen=True)
class Scene:
    lines: tuple[Message, ...] = field(repr=False)
    links: tuple[tuple[int, int], ...]
    score: Optional[float] = None

    def as_dict(self, *, show_text=False):
        data = {
            "day": self.lines[0].day,
            "start": self.lines[0].pos,
            "end": self.lines[-1].pos,
            "speakers": list(dict.fromkeys(m.who for m in self.lines)),
            "links": self.links,
        }
        if self.score is not None:
            data["score"] = round(self.score, 6)
        if show_text:
            data["lines"] = [
                {"pos": m.pos, "time": m.at.isoformat(), "who": m.who, "text": m.text}
                for m in self.lines
            ]
        return data


def chunks(messages):
    """Yield chronologically ordered, non-overlapping text passages."""
    if not messages:
        return
    start = 0
    for i, m in enumerate(messages):
        if i == 0:
            continue
        prev = messages[i - 1]
        if i - start >= 24 or starts_session(prev, m):
            yield messages[start:i]
            start = i
    yield messages[start:]


def _tokens(text):
    for word in re.findall(r"[\u3400-\u9fff]+|[^\W_\u3400-\u9fff]+", text.casefold()):
        if "\u3400" <= word[0] <= "\u9fff":
            yield from word
            yield from (a + b for a, b in zip(word, word[1:]))
        else:
            yield word


def tfidf(documents, *, query=None):
    """Yield normalized sparse TF-IDF vectors. Optional query is scored first, outside IDF."""
    counts = [Counter(_tokens(d)) for d in documents]
    freq = Counter(word for c in counts for word in c)

    def normalized(c):
        tfidf = {
            k: (1 + math.log(v)) * (1 + math.log((1 + len(counts)) / (1 + freq[k])))
            for k, v in c.items()
        }
        norm = math.sqrt(sum(v * v for v in tfidf.values())) or 1
        return {k: v / norm for k, v in tfidf.items()}

    if query is not None:
        yield normalized(Counter(_tokens(query)))
    for count in counts:
        yield normalized(count)


def _lexical(query, documents):
    vectors = tfidf(documents, query=query)
    q = next(vectors)
    if not q:
        raise InputError("本地词项检索需要汉字、字母或数字。")
    for vec in vectors:
        yield sum(q.get(k, 0) * v for k, v in vec.items())


def _body(scene: Scene):
    return "\n".join(m.text for m in scene.lines)


def find_scenes(
    transcript: Transcript,
    *,
    query="",
    similar=None,
    at=None,
    pair=(),
    quoted=False,
    since="",
    until="",
    one_per_year=False,
    limit=8,
    model_dir=None,
    exclude=(),
) -> list[Scene]:
    """Return ranked passages. Pair means co-presence, or an explicit pair link with quoted."""
    if not isinstance(query, str) or (query and not query.strip()):
        raise InputError("检索词不能为空。")
    if sum((bool(query), similar is not None, at is not None)) > 1:
        raise InputError("检索词、相似段落和定位编号只能选一个。")
    if model_dir is not None and not (query or similar is not None):
        raise InputError("模型检索需要关键词或种子段落。")
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise InputError("返回段落数须为 1 至 1000。")
    items = transcript.select(since, until)
    if pair and (len(pair) != 2 or len(set(pair)) != 2 or not set(pair) <= {m.who for m in items}):
        raise InputError("请指定此范围内两个不同的 P 编号。")
    needle = at if at is not None else similar
    if needle is not None and (
        type(needle) is not int or not items[0].pos <= needle <= items[-1].pos
    ):
        raise InputError("目标编号不在所选范围。")
    rows = transcript.messages
    candidates = []
    for part in chunks(items):
        links = tuple(
            (m.pos, m.target)
            for m in part
            if m.target is not None and m.target >= items[0].pos and rows[m.target - 1].who != m.who
        )
        scene = Scene(part, links)
        if similar is not None and part[0].pos <= similar <= part[-1].pos:
            query = _body(scene)
            continue
        if at is not None and not part[0].pos <= at <= part[-1].pos:
            continue
        if quoted:
            if not links or (
                pair and not any({rows[i - 1].who, rows[j - 1].who} == set(pair) for i, j in links)
            ):
                continue
        elif pair and not set(pair) <= {m.who for m in part}:
            continue
        candidates.append(scene)

    if query and candidates:
        documents = [_body(s) for s in candidates]
        if model_dir is None:
            scores = _lexical(query, documents)
        else:
            from .semantic import cosine

            scores = cosine(model_dir, query, documents)
        candidates = [
            Scene(s.lines, s.links, float(v)) for s, v in zip(candidates, scores) if v > 0
        ]
        candidates.sort(key=lambda s: -s.score)
    elif at is None:
        candidates.sort(
            key=lambda s: (-len(s.links), -len({m.who for m in s.lines}), -len(s.lines))
        )
    if exclude:
        candidates = [s for s in candidates if s.lines[0].pos not in exclude]
    if one_per_year:
        found = {}
        for scene in candidates:
            found.setdefault(scene.lines[0].day[:4], scene)
        candidates = sorted(list(found.values())[:limit], key=lambda s: s.lines[0].day)
    return candidates[:limit]
