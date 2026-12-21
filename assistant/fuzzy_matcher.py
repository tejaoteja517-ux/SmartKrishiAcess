"""
Pure-Python fuzzy string matching with optional RapidFuzz acceleration.
Enforces strict similarity thresholds so unrelated terms never falsely match.
"""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Iterable, Optional, Tuple

try:
    from rapidfuzz import fuzz as _rf_fuzz  # type: ignore
    HAS_RAPIDFUZZ = True
except ImportError:
    _rf_fuzz = None
    HAS_RAPIDFUZZ = False


def damerau_levenshtein_similarity(a: str, b: str) -> float:
    """Normalized similarity in [0.0, 1.0] using optimal string alignment distance."""
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    la, lb = len(a), len(b)
    if abs(la - lb) > max(la, lb) * 0.6:
        return 0.0

    d = [[0] * (lb + 1) for _ in range(la + 1)]
    for i in range(la + 1):
        d[i][0] = i
    for j in range(lb + 1):
        d[0][j] = j

    for i in range(1, la + 1):
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            d[i][j] = min(
                d[i - 1][j] + 1,      # deletion
                d[i][j - 1] + 1,      # insertion
                d[i - 1][j - 1] + cost,  # substitution
            )
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + cost)  # transposition

    dist = d[la][lb]
    return 1.0 - (dist / max(la, lb))


def string_similarity(a: str, b: str) -> float:
    """Compute similarity score in [0.0, 1.0] between two normalized strings."""
    a_clean = a.strip().lower()
    b_clean = b.strip().lower()
    if not a_clean or not b_clean:
        return 0.0
    if a_clean == b_clean:
        return 1.0

    if HAS_RAPIDFUZZ and _rf_fuzz is not None:
        return float(_rf_fuzz.ratio(a_clean, b_clean)) / 100.0

    dl_sim = damerau_levenshtein_similarity(a_clean, b_clean)
    seq_sim = SequenceMatcher(None, a_clean, b_clean).ratio()
    return round((dl_sim * 0.65) + (seq_sim * 0.35), 4)


def best_fuzzy_match(
    candidates: Iterable[str],
    targets: dict[str, Tuple[int, str]],
    threshold: float = 0.76,
) -> Optional[Tuple[int, str, float, str]]:
    """
    Match candidate n-grams/tokens against targets {alias_text: (entity_id, canonical_name)}.
    Returns (entity_id, canonical_name, score, matched_alias) or None.
    """
    best_score = 0.0
    best_result: Optional[Tuple[int, str, float, str]] = None

    for cand in candidates:
        if len(cand) < 2:
            continue
        # Fast exact check first
        if cand in targets:
            eid, cname = targets[cand]
            return (eid, cname, 1.0, cand)

        for alias_text, (eid, cname) in targets.items():
            # Avoid matching short English tokens against Kannada or vice versa
            if cand.isascii() != alias_text.isascii():
                continue
            if abs(len(cand) - len(alias_text)) > max(3, int(len(alias_text) * 0.5)):
                continue
            score = string_similarity(cand, alias_text)
            if score >= threshold and score > best_score:
                best_score = score
                best_result = (eid, cname, score, alias_text)

    return best_result
