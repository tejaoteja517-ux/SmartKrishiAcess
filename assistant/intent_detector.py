"""
Weighted rule-based intent detector supporting 12 agricultural intents
and context-aware follow-up detection.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from assistant.entity_extractor import ExtractedEntities
from assistant.kannada_dictionary import INTENT_KEYWORDS
from assistant.query_normalizer import NormalizedQuery


@dataclass
class IntentResult:
    intent: str
    confidence: float
    scores: dict[str, float]


def detect_intent(
    nq: NormalizedQuery,
    entities: ExtractedEntities,
    context: Optional[dict[str, Any]] = None,
) -> IntentResult:
    scores: dict[str, float] = {intent: 0.0 for intent in INTENT_KEYWORDS}
    norm_text = nq.normalized_text
    token_set = set(nq.tokens + nq.stemmed_tokens)

    # 1. Keyword weighted scoring
    for intent, kw_weights in INTENT_KEYWORDS.items():
        for kw, weight in kw_weights.items():
            if " " in kw:
                if kw in norm_text:
                    scores[intent] += weight
            else:
                if kw in token_set or kw in norm_text:
                    scores[intent] += weight

    # 2. Entity-driven boosts
    if entities.is_comparison_request:
        scores["compare_crop_prices"] += 3.0

    if entities.is_historical_request:
        scores["historical_crop_price"] += 2.8

    if entities.apmc:
        scores["apmc_specific_price"] += 2.6
        if any(w in norm_text for w in ("ವಿಳಾಸ", "ಸಮಯ", "ದೂರವಾಣಿ", "address", "hours", "contact")):
            scores["market_information"] += 3.5

    if entities.district and not entities.apmc:
        if any(w in norm_text for w in ("ಬೆಲೆ", "ದರ", "ಎಷ್ಟು", "price", "rate")) or (
            context and context.get("last_crop_id")
        ):
            scores["crop_price_by_district"] += 2.0

    if entities.my_district_requested:
        scores["crop_price_by_district"] += 2.2

    if entities.agri_category:
        scores["crop_information"] += 2.2

    if entities.scheme_keywords:
        scores["government_scheme"] += 3.2

    if entities.crop:
        # Having a crop boosts price/info intents slightly
        if scores["crop_information"] == 0 and scores["government_scheme"] == 0:
            scores["current_crop_price"] += 1.2

    # 3. Follow-up context handling (e.g., "ಶಿವಮೊಗ್ಗದಲ್ಲಿ ಎಷ್ಟು?" or "ಈರುಳ್ಳಿ?")
    if context and context.get("last_intent"):
        last_intent = context["last_intent"]
        if len(nq.tokens) <= 4:
            if entities.district and not entities.crop and context.get("last_crop_id"):
                scores["crop_price_by_district"] += 2.5
            elif entities.crop and not entities.district and last_intent in (
                "current_crop_price",
                "crop_price_by_district",
                "apmc_specific_price",
                "compare_crop_prices",
                "historical_crop_price",
            ):
                scores[last_intent] += 1.5

    # 4. Select winning intent
    best_intent = max(scores, key=lambda k: scores[k])
    best_score = scores[best_intent]

    if best_score < 1.0:
        # Fallback if a crop was clearly named without price/info words
        if entities.crop:
            best_intent = "current_crop_price"
            best_score = 1.8
        elif entities.district:
            best_intent = "crop_price_by_district"
            best_score = 1.6
        else:
            best_intent = "help_navigation"
            best_score = 0.6

    # Convert unbounded score to clean confidence in [0.35, 0.99]
    confidence = round(min(0.99, max(0.35, best_score / (best_score + 2.5))), 2)
    return IntentResult(intent=best_intent, confidence=confidence, scores=scores)
