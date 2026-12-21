"""
Synonym and alias matching across DB-loaded crops, districts, APMCs,
and static agricultural terminology.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from assistant.fuzzy_matcher import best_fuzzy_match
from assistant.kannada_dictionary import DictionarySnapshot
from assistant.query_normalizer import NormalizedQuery


@dataclass
class EntityMatch:
    entity_id: int
    canonical_name_kn: str
    score: float
    matched_text: str
    match_type: str  # exact | fuzzy


def match_entity_from_targets(
    nq: NormalizedQuery,
    targets: dict[str, tuple[int, str]],
    fuzzy_threshold: float = 0.77,
) -> Optional[EntityMatch]:
    """Check multi-word n-grams first, then single tokens, then fuzzy matching."""
    # 1. Exact n-gram / token match (prefer longer n-grams first)
    for gram in nq.ngrams:
        if gram in targets:
            eid, cname = targets[gram]
            return EntityMatch(
                entity_id=eid,
                canonical_name_kn=cname,
                score=1.0,
                matched_text=gram,
                match_type="exact",
            )

    # 2. Fuzzy match across n-grams and stemmed tokens
    candidates = list(dict.fromkeys(nq.stemmed_tokens + nq.tokens + nq.ngrams))
    fuzzy_res = best_fuzzy_match(candidates, targets, threshold=fuzzy_threshold)
    if fuzzy_res:
        eid, cname, score, alias_used = fuzzy_res
        return EntityMatch(
            entity_id=eid,
            canonical_name_kn=cname,
            score=round(score, 3),
            matched_text=alias_used,
            match_type="fuzzy",
        )
    return None


def find_crop_match(nq: NormalizedQuery, snap: DictionarySnapshot) -> Optional[EntityMatch]:
    return match_entity_from_targets(nq, snap.crop_targets, fuzzy_threshold=0.77)


def find_district_match(nq: NormalizedQuery, snap: DictionarySnapshot) -> Optional[EntityMatch]:
    return match_entity_from_targets(nq, snap.district_targets, fuzzy_threshold=0.78)


def find_apmc_match(nq: NormalizedQuery, snap: DictionarySnapshot) -> Optional[EntityMatch]:
    return match_entity_from_targets(nq, snap.apmc_targets, fuzzy_threshold=0.78)
