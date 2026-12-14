"""Deterministic descriptive statistics. No raw text, source hashes or platform IDs in results."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import median
from typing import Iterable

from .model import InputError, Message, Transcript

PAUSE_SECONDS = 30 * 60


def starts_session(previous: Message, current: Message) -> bool:
    """Start at local midnight or after at least 30 minutes of silence."""
    return (
        previous.day != current.day or (current.at - previous.at).total_seconds() >= PAUSE_SECONDS
    )


def _bucket():
    return {"messages": 0, "by": Counter(), "quotes": 0, "terms": {}}


def _person():
    return {
        "messages": 0,
        "characters": 0,
        "days": 0,
        "first": 0,
        "last": 0,
        "starts": 0,
        "quotes_sent": 0,
        "quotes_received": 0,
        "switches": 0,
        "echoes": 0,
    }


def _terms(values):
    if isinstance(values, (str, bytes)):
        raise InputError("terms 需要词语列表。")
    values = list(values)
    if len(values) > 24 or any(
        not isinstance(t, str) or not t.strip() or len(t) > 40 or not t.isprintable()
        for t in values
    ):
        raise InputError("最多指定 24 个词，每个词 1 至 40 个可打印字符。")
    if len({t.casefold() for t in values}) != len(values):
        raise InputError("请去掉重复的词。")
    return {t: t.casefold() for t in values}


def _streak(days):
    best = current = 0
    last = None
    for day in days:
        d = date.fromisoformat(day)
        current = current + 1 if last and d - last == timedelta(days=1) else 1
        last = d
        best = max(best, current)
    return best


def _median(values):
    return round(median(values), 6) if values else None


def analyze(
    transcript: Transcript, *, since: str = "", until: str = "", terms: Iterable[str] = ()
) -> dict:
    """Aggregate exactly one transcript. Date filters are inclusive in its timezone."""
    return _aggregate(transcript, transcript.select(since, until), terms)


def _matches(text, pattern, exact=False, exclude=()):
    """Match casefolded text, ignoring only occurrences inside excluded phrases."""
    if exact:
        return text.strip() == pattern
    if pattern not in text:
        return False
    if not exclude:
        return True
    # Look around each hit, keeping independent mentions in the same message.
    start = text.find(pattern)
    while start >= 0:
        end = start + len(pattern)
        if not any(
            text.find(word, max(0, end - len(word)), start + len(word)) >= 0 for word in exclude
        ):
            return True
        start = text.find(pattern, start + 1)
    return False


def _aggregate(transcript, messages, terms, exact_terms=(), term_exclusions=None):
    """Compute a contiguous, non-empty slice without copying the surrounding source."""
    patterns = _terms(terms)
    excluded = term_exclusions or {}
    days = {}
    months = defaultdict(_bucket)
    years = defaultdict(_bucket)
    people = defaultdict(_person)
    hour = [0] * 24
    weekday = [0] * 7
    gaps = defaultdict(list)
    directed = defaultdict(Counter)
    previous = None
    cross_boundary = 0
    self_quotes = 0
    for m in messages:
        p = m.who
        d = m.day
        person = people[p]
        year = years[d[:4]]
        month = months[d[:7]]
        for bucket in (year, month):
            bucket["messages"] += 1
            bucket["by"][p] += 1
        if patterns:
            text = m.text.casefold()
            for term, pattern in patterns.items():
                if _matches(text, pattern, term in exact_terms, excluded.get(term, ())):
                    for bucket in (year, month):
                        bucket["terms"].setdefault(term, Counter())[p] += 1

        if d not in days:
            days[d] = {"messages": 0, "by": Counter(), "first": p, "last": p}
            person["first"] += 1
        day = days[d]
        if p not in day["by"]:
            person["days"] += 1
        day["messages"] += 1
        day["by"][p] += 1
        day["last"] = p
        hour[m.at.hour] += 1
        weekday[m.at.weekday()] += 1
        person["messages"] += 1
        person["characters"] += sum(not char.isspace() for char in m.text)

        if previous is None or starts_session(previous, m):
            person["starts"] += 1
        elif previous.who != p:
            gaps[p].append((m.at - previous.at).total_seconds())
            person["switches"] += 1
            if m.text.strip().casefold() == previous.text.strip().casefold():
                person["echoes"] += 1
        previous = m

        if m.target is not None:
            original = transcript.messages[m.target - 1]
            if m.target < messages[0].pos:
                cross_boundary += 1
            elif original.who == p:
                self_quotes += 1
            else:
                person["quotes_sent"] += 1
                people[original.who]["quotes_received"] += 1
                year["quotes"] += 1
                month["quotes"] += 1
                directed[p, original.who][d[:4]] += 1

    for day in days.values():
        people[day["last"]]["last"] += 1
    for p, person in people.items():
        person["median_gap_seconds"] = _median(gaps[p])
    edges = [
        {"from": a, "to": b, "quotes": sum(counts.values()), "years": dict(counts)}
        for (a, b), counts in directed.items()
    ]
    edges.sort(key=lambda e: (-e["quotes"], int(e["from"][1:]), int(e["to"][1:])))
    for period in (months, years):
        for bucket in period.values():
            bucket["by"] = dict(bucket["by"])
            bucket["terms"] = {t: dict(values) for t, values in bucket["terms"].items()}
    for day in days.values():
        day["by"] = dict(day["by"])

    return {
        "schema": 1,
        "kind": transcript.kind,
        "period": {"start": messages[0].iso_time, "end": messages[-1].iso_time},
        **({"time_precision": "minute"} if messages[0].minute_precision else {}),
        "summary": {
            "messages": len(messages),
            "speakers": len(people),
            "days": len(days),
            "shared_days": sum(len(day["by"]) > 1 for day in days.values()),
            "longest_streak": _streak(days),
            "sessions": sum(p["starts"] for p in people.values()),
            "quotes": sum(e["quotes"] for e in edges),
            "self_quotes": self_quotes,
            "outside_quotes": cross_boundary,
        },
        "people": dict(people),
        "days": days,
        "months": dict(months),
        "years": dict(years),
        "hours": hour,
        "weekdays": weekday,
        "edges": edges,
        "terms": list(patterns),
    }
