"""Find distant word echoes and group conversations using local vectors."""

from __future__ import annotations

import math
from collections import Counter
from heapq import nsmallest

from .model import InputError
from .scenes import _tokens, chunks, tfidf


def _sparse(vectors):
    def score(indices):
        center = Counter()
        for i in indices:
            center.update(vectors[i])
        norm = math.sqrt(sum(v * v for v in center.values())) or 1
        return [sum(v * center[t] for t, v in row.items()) / norm for row in vectors]

    return score


def _dense(vectors):
    import numpy as np

    def score(indices):
        center = vectors[indices].sum(axis=0)
        center /= max(np.linalg.norm(center), 1e-12)
        return (vectors @ center).tolist()

    return score


def _cluster(count, k, score):
    """Spherical k-means. First point, then farthest from its closest existing center."""
    centers = [score([0])]
    while len(centers) < k:
        scores = [max(col) for col in zip(*centers)]
        farthest = min(range(count), key=scores.__getitem__)
        if scores[farthest] >= 1 - 1e-6:
            break
        centers.append(score([farthest]))
    previous = None
    for _ in range(20):
        groups = [[] for _ in centers]
        for i, col in enumerate(zip(*centers)):
            groups[max(range(len(col)), key=col.__getitem__)].append(i)
        groups = [g for g in groups if g]
        if groups == previous:
            break
        previous = groups
        centers = [score(g) for g in groups]
    return [sorted(g, key=lambda i: -weights[i]) for g, weights in zip(groups, centers)]


def callbacks(messages):
    """Surface pairs of distant scenes with distinctive shared words.

    No query is required. Retain positions and counts only. A term contributes
    at most 66 pairs even when it is ubiquitous in a large conversation.
    """
    if (messages[-1].at.date() - messages[0].at.date()).days < 30:
        return []
    postings = {}
    windows = []
    for part in chunks(messages):
        if len(part) < 2:
            continue
        terms = set()
        for m in part:
            for t in _tokens(m.text[:1024]):
                if 2 <= len(t) <= 32 and t.isalpha():
                    terms.add(t)
                if len(terms) == 512:
                    break
            if len(terms) == 512:
                break
        if len(terms) < 3:
            continue
        for t in terms:
            row = postings.setdefault(t, [])
            if len(row) <= 12:
                row.append(len(windows))
        windows.append((part[0].pos, part[0].at.date().toordinal(), len(terms)))

    # Reference a short posting list once per hit. Avoid materializing every
    # pair. Keep three possible earlier partners per window before deduplication.
    links = [[] for _ in windows]
    for row in postings.values():
        if 2 <= len(row) <= 12 and windows[row[-1]][1] - windows[row[0]][1] >= 30:
            for i in row[1:]:
                links[i].append(row)
    del postings
    choices = []
    for j, records in enumerate(links):
        weights = Counter()
        counts = Counter()
        for row in records:
            contribution = round(1000 * math.sqrt(2 / len(row)))
            for i in row:
                if windows[j][1] - windows[i][1] < 30:
                    break
                weights[i] += contribution
                counts[i] += 1
        candidates = []
        for i, weight in weights.items():
            age = windows[j][1] - windows[i][1]
            # A lone short token among many words is rarely informative.
            if counts[i] < 2 and max(windows[i][2], windows[j][2]) >= 26:
                continue
            rank = (
                weight
                * (1 + math.log1p(age / 365) * 0.38)
                / (windows[i][2] * windows[j][2]) ** 0.19
            )
            candidates.append((-rank, i, j, counts[i]))
        choices.extend(nsmallest(3, candidates))

    used, dates, pairs = set(), set(), []
    for _, i, j, count in sorted(choices):
        a, b = windows[i], windows[j]
        if i in used or j in used or (a[1], b[1]) in dates:
            continue
        used.update((i, j))
        dates.add((a[1], b[1]))
        pairs.append({"before": a[0], "after": b[0], "days": b[1] - a[1], "shared_terms": count})
        if len(pairs) == 24:
            break
    return pairs


def discover(tx, *, k=3, model_dir=None, since="", until=""):
    """One representative per observed year, selected by closeness to the cluster center."""
    if type(k) is not int or not 1 <= k <= 30:
        raise InputError("分组数需要在 1 至 30 之间。")
    parts = []
    documents = []
    for part in chunks(tx.select(since, until)):
        if len(part) < 3 or len({m.who for m in part}) < 2:
            continue
        text = "\n".join(m.text for m in part)
        if sum(c.isalnum() for c in text) < 20:
            continue
        parts.append(part)
        documents.append(text)
    if not parts:
        return []
    if model_dir is None:
        score = _sparse(list(tfidf(documents)))
    else:
        from .semantic import embeddings

        score = _dense(embeddings(model_dir, documents))
    result = []
    for group in _cluster(len(parts), min(k, len(parts)), score):
        reps = {}
        counts = Counter()
        for i in group:
            part = parts[i]
            year = part[0].day[:4]
            counts[year] += 1
            reps.setdefault(year, {"start": part[0].pos, "end": part[-1].pos})
        result.append(
            {
                "passages": len(group),
                "years": {y: {"passages": counts[y], **reps[y]} for y in sorted(reps)},
            }
        )
    return sorted(result, key=lambda d: -d["passages"])
