"""
SQLite-backed conversation context manager for follow-up questions.
Maintains last_crop_id, last_district_id, last_apmc_id, last_date, and last_intent.
Explicit new entities always override prior context.
"""

from __future__ import annotations

from typing import Any, Optional

from assistant.entity_extractor import ExtractedEntities
from database.db import get_db


def get_context(session_key: str) -> Optional[dict[str, Any]]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM assistant_context WHERE session_key = ?",
            (session_key,),
        ).fetchone()
    return dict(row) if row else None


def clear_context(session_key: str) -> None:
    with get_db() as conn:
        conn.execute("DELETE FROM assistant_context WHERE session_key = ?", (session_key,))


def resolve_effective_entities(
    entities: ExtractedEntities,
    context: Optional[dict[str, Any]],
    farmer_default_district_id: Optional[int],
    intent: str,
) -> dict[str, Any]:
    """
    Combine newly extracted entities with prior conversation context and farmer's
    default district. Explicit new information ALWAYS overrides old context.
    """
    crop_id = entities.crop.entity_id if entities.crop else None
    district_id = entities.district.entity_id if entities.district else None
    apmc_id = entities.apmc.entity_id if entities.apmc else None
    target_date = entities.target_date

    used_context_crop = False
    used_context_district = False
    used_default_district = False

    if apmc_id is None and context and context.get("last_apmc_id"):
        if intent in ("apmc_specific_price", "historical_crop_price", "current_crop_price"):
            apmc_id = context["last_apmc_id"]

    if target_date is None and context and context.get("last_date"):
        if intent in (
            "apmc_specific_price",
            "current_crop_price",
            "crop_price_by_district",
            "historical_crop_price",
        ):
            target_date = context["last_date"]

    # Follow-up crop inheritance (e.g., "ಶಿವಮೊಗ್ಗದಲ್ಲಿ ಎಷ್ಟು?" after asking about Tomato)
    if crop_id is None and context and context.get("last_crop_id"):
        if intent in (
            "current_crop_price",
            "crop_price_by_district",
            "apmc_specific_price",
            "historical_crop_price",
            "highest_market_price",
            "lowest_market_price",
            "compare_crop_prices",
        ):
            # Only inherit crop when user asked a follow-up price/district/comparison question
            # (not when explicitly asking general market info or unrelated help)
            crop_id = context["last_crop_id"]
            used_context_crop = True

    # District resolution:
    # 1) Explicit "my district" -> farmer's logged-in district
    if entities.my_district_requested and farmer_default_district_id:
        district_id = farmer_default_district_id
        used_default_district = True
    # 2) Explicit district or APMC-derived district already set above
    elif district_id is None:
        # If user changed crop (e.g., "ಈರುಳ್ಳಿ ಬೆಲೆ ಎಷ್ಟು?"), use farmer's logged-in district
        # or previous context district if farmer is anonymous
        if farmer_default_district_id and intent in ("current_crop_price", "crop_price_by_district", "historical_crop_price"):
            # If user previously asked about a specific other district and did NOT specify a new crop, keep context district;
            # if they specified a new crop without a district, prefer context district if it's from same session or farmer default
            if context and context.get("last_district_id") and not entities.crop:
                district_id = context["last_district_id"]
                used_context_district = True
            else:
                district_id = farmer_default_district_id
                used_default_district = True
        elif context and context.get("last_district_id"):
            district_id = context["last_district_id"]
            used_context_district = True

    return {
        "crop_id": crop_id,
        "district_id": district_id,
        "apmc_id": apmc_id,
        "target_date": target_date,
        "used_context_crop": used_context_crop,
        "used_context_district": used_context_district,
        "used_default_district": used_default_district,
    }


def save_context(
    session_key: str,
    farmer_id: Optional[int],
    crop_id: Optional[int],
    district_id: Optional[int],
    apmc_id: Optional[int],
    target_date: Optional[str],
    intent: str,
) -> None:
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO assistant_context
                (session_key, farmer_id, last_crop_id, last_district_id, last_apmc_id, last_date, last_intent, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now', 'localtime'))
            ON CONFLICT(session_key) DO UPDATE SET
                farmer_id = COALESCE(excluded.farmer_id, assistant_context.farmer_id),
                last_crop_id = COALESCE(excluded.last_crop_id, assistant_context.last_crop_id),
                last_district_id = COALESCE(excluded.last_district_id, assistant_context.last_district_id),
                last_apmc_id = COALESCE(excluded.last_apmc_id, assistant_context.last_apmc_id),
                last_date = COALESCE(excluded.last_date, assistant_context.last_date),
                last_intent = excluded.last_intent,
                updated_at = datetime('now', 'localtime')
            """,
            (session_key, farmer_id, crop_id, district_id, apmc_id, target_date, intent),
        )
