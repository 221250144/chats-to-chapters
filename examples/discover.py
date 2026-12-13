"""Explore recurring multi-speaker passages before choosing search terms."""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path

from chat_yearbook import InputError, load
from chat_yearbook.scenes import chunks, tfidf

SAMPLE = Path(__file__).resolve().parents[1] / "chat_yearbook" / "samples" / "group.jsonl"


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


def discover(tx, *, k=3, model_dir=None):
    """One representative per observed year, selected by closeness to the cluster center."""
    if type(k) is not int or not 1 <= k <= 30:
        raise InputError("分组数需要在 1 至 30 之间。")
    parts = []
    documents = []
    for part in chunks(tx.messages):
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
        from chat_yearbook.semantic import embeddings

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path, default=SAMPLE)
    parser.add_argument("--clusters", type=int, default=3)
    parser.add_argument("--model-dir", type=Path)
    args = parser.parse_args()
    try:
        result = discover(load(args.file), k=args.clusters, model_dir=args.model_dir)
    except InputError as e:
        parser.error(str(e))
    except OSError:
        parser.error("无法读取输入文件。")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
