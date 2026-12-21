"""
Main Assistant Service orchestrating normalization, dictionary lookup,
entity extraction, intent detection, context resolution, SQL retrieval,
Kannada template response generation, latency measurement, and conversation logging.
"""

from __future__ import annotations

import json
import time
from typing import Any, Optional

from assistant.context_manager import (
    get_context,
    resolve_effective_entities,
    save_context,
)
from assistant.database_retriever import retrieve_for_intent
from assistant.entity_extractor import extract_entities
from assistant.intent_detector import detect_intent
from assistant.kannada_dictionary import get_dictionary_snapshot
from assistant.query_normalizer import normalize_query
from assistant.response_generator import generate_response
from database.db import get_db


def process_farmer_query(
    query_text: str,
    session_key: str,
    farmer_id: Optional[int] = None,
    farmer_default_district_id: Optional[int] = None,
    was_voice: bool = False,
) -> dict[str, Any]:
    start_ns = time.perf_counter_ns()

    snap = get_dictionary_snapshot()
    nq = normalize_query(query_text)
    context = get_context(session_key)
    entities = extract_entities(nq, snap)
    intent_res = detect_intent(nq, entities, context=context)
    effective = resolve_effective_entities(
        entities=entities,
        context=context,
        farmer_default_district_id=farmer_default_district_id,
        intent=intent_res.intent,
    )

    retrieved = retrieve_for_intent(
        intent=intent_res.intent,
        nq=nq,
        entities=entities,
        effective=effective,
        snap=snap,
    )
    resp = generate_response(intent=intent_res.intent, retrieved=retrieved, effective=effective)

    # Persist updated context only when a valid entity was resolved
    save_context(
        session_key=session_key,
        farmer_id=farmer_id,
        crop_id=effective.get("crop_id"),
        district_id=effective.get("district_id"),
        apmc_id=effective.get("apmc_id"),
        target_date=effective.get("target_date"),
        intent=intent_res.intent,
    )

    elapsed_ms = round((time.perf_counter_ns() - start_ns) / 1_000_000.0, 2)

    # Persist conversation log
    entities_payload = entities.to_dict()
    entities_payload["effective_crop_id"] = effective.get("crop_id")
    entities_payload["effective_district_id"] = effective.get("district_id")
    entities_payload["used_context_crop"] = effective.get("used_context_crop")

    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO assistant_conversations
                (farmer_id, session_key, user_query_raw, user_query_normalized,
                 detected_intent, confidence_score, extracted_entities_json,
                 response_text_kn, response_type, latency_ms, was_voice)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                farmer_id,
                session_key,
                query_text.strip(),
                nq.normalized_text,
                intent_res.intent,
                intent_res.confidence,
                json.dumps(entities_payload, ensure_ascii=False),
                resp.answer_kn,
                resp.response_type,
                elapsed_ms,
                1 if was_voice else 0,
            ),
        )

    return {
        "query_raw": query_text,
        "query_normalized": nq.normalized_text,
        "intent": intent_res.intent,
        "confidence": intent_res.confidence,
        "entities": entities_payload,
        "answer_kn": resp.answer_kn,
        "spoken_kn": resp.spoken_kn,
        "response_type": resp.response_type,
        "cards": resp.cards,
        "suggestions_kn": resp.suggestions_kn,
        "compare_crop_id": resp.compare_crop_id,
        "latency_ms": elapsed_ms,
    }
