"""Conservative one-to-one matching. AI suggestions never reserve records."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from difflib import SequenceMatcher
import re


def canonical(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (value or "").casefold())


@dataclass(frozen=True)
class Record:
    key: str
    identifier: str
    name: str
    amount: Decimal
    document: str = ""
    date: str = ""


@dataclass(frozen=True)
class Match:
    left_key: str
    right_key: str
    stage: str


@dataclass(frozen=True)
class Suggestion:
    left_key: str
    right_key: str
    similarity: float
    status: str = "REVIEW_ONLY"


@dataclass(frozen=True)
class Result:
    matches: tuple[Match, ...]
    suggestions: tuple[Suggestion, ...]
    remaining_left: tuple[str, ...]
    remaining_right: tuple[str, ...]


def _validate(records: list[Record]) -> None:
    keys = [r.key for r in records]
    if any(not k.strip() for k in keys) or len(keys) != len(set(keys)):
        raise ValueError("Each input record requires a unique, nonempty key")
    if any(not isinstance(r.amount, Decimal) or not r.amount.is_finite() for r in records):
        raise ValueError("Amounts must be finite Decimal values")


def _name_similarity(a: Record, b: Record) -> float:
    return SequenceMatcher(None, canonical(a.name), canonical(b.name)).ratio()


def _can_compare(a: Record, b: Record, tolerance: Decimal) -> bool:
    if abs(a.amount - b.amount) > tolerance:
        return False
    doc_a, doc_b = canonical(a.document), canonical(b.document)
    # Two different explicit document references must not be silently reconciled.
    return not (doc_a and doc_b and doc_a != doc_b)


def _eligible(stage: str, a: Record, b: Record, tolerance: Decimal,
              name_threshold: float) -> bool:
    if not _can_compare(a, b, tolerance):
        return False
    aid, bid = canonical(a.identifier), canonical(b.identifier)
    an, bn = canonical(a.name), canonical(b.name)
    ad, bd = canonical(a.document), canonical(b.document)
    same_id = bool(aid and bid and aid == bid)
    if stage == "EXACT_DOCUMENT":
        return same_id and bool(ad and bd and ad == bd)
    if stage == "EXACT_IDENTIFIER":
        return same_id
    if stage == "EXACT_PARTY":
        return bool(an and bn and an == bn)
    if stage == "IDENTIFIER_NAME_SIMILARITY":
        return same_id and _name_similarity(a, b) >= name_threshold
    raise ValueError("Unknown matching stage")


def reconcile(books: list[Record], source: list[Record],
              *, tolerance: Decimal = Decimal("0"),
              name_threshold: float = 0.80, suggestion_limit: int = 3) -> Result:
    """Each stage commits only mutually unique matches; fuzzy results are advisory."""
    _validate(books)
    _validate(source)
    if not isinstance(tolerance, Decimal) or tolerance < 0 or not tolerance.is_finite():
        raise ValueError("Tolerance must be a nonnegative finite Decimal")
    if not 0 <= name_threshold <= 1 or suggestion_limit < 0:
        raise ValueError("Invalid matching thresholds")
    left = {r.key: r for r in books}
    right = {r.key: r for r in source}
    used_left: set[str] = set()
    used_right: set[str] = set()
    confirmed: list[Match] = []
    stages = ("EXACT_DOCUMENT", "EXACT_IDENTIFIER", "EXACT_PARTY",
              "IDENTIFIER_NAME_SIMILARITY")
    for stage in stages:
        candidates = [(lk, rk) for lk in sorted(left) if lk not in used_left
                      for rk in sorted(right) if rk not in used_right
                      if _eligible(stage, left[lk], right[rk], tolerance, name_threshold)]
        lc = Counter(lk for lk, _ in candidates)
        rc = Counter(rk for _, rk in candidates)
        for lk, rk in candidates:
            if lc[lk] == 1 and rc[rk] == 1:
                confirmed.append(Match(lk, rk, stage))
                used_left.add(lk)
                used_right.add(rk)
    suggestions: list[Suggestion] = []
    # Only unmatched populations reach the heavy-fuzzy review stage.
    for lk in sorted(set(left) - used_left):
        ranked = sorted(
            ((rk, _name_similarity(left[lk], right[rk]))
             for rk in set(right) - used_right),
            key=lambda item: (-item[1], item[0]),
        )
        suggestions.extend(Suggestion(lk, rk, round(score, 4))
                           for rk, score in ranked[:suggestion_limit] if score > 0)
    return Result(tuple(confirmed), tuple(suggestions),
                  tuple(sorted(set(left) - used_left)),
                  tuple(sorted(set(right) - used_right)))


def approve_suggestion(result: Result, suggestion: Suggestion) -> Result:
    """Explicit manual acceptance, fail closed if either record is already allocated."""
    if suggestion not in result.suggestions or suggestion.status != "REVIEW_ONLY":
        raise ValueError("Suggestion is not in the pending review population")
    if suggestion.left_key not in result.remaining_left or suggestion.right_key not in result.remaining_right:
        raise ValueError("Record was already consumed")
    new_matches = result.matches + (Match(suggestion.left_key, suggestion.right_key, "MANUAL_APPROVAL"),)
    return Result(new_matches, tuple(s for s in result.suggestions
                                     if s.left_key != suggestion.left_key and s.right_key != suggestion.right_key),
                  tuple(k for k in result.remaining_left if k != suggestion.left_key),
                  tuple(k for k in result.remaining_right if k != suggestion.right_key))
