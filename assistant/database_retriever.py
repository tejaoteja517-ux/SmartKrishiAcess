"""
Direct parameterized SQL retrieval for the Kannada rule-based assistant.
Single source of truth—always queries live SQLite records with no stale price caching.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Optional

from assistant.date_utils import kolkata_today
from assistant.entity_extractor import ExtractedEntities
from assistant.kannada_dictionary import DictionarySnapshot
from assistant.query_normalizer import NormalizedQuery
from database.db import get_db
from services.comparison_service import compare_crop_across_apmcs
from services.price_service import get_crop_price_history


def _date_window(target_date: Optional[str]) -> tuple[str, str]:
    """Return (start_date, end_date) inclusive: exact date if specified, else last 2 days."""
    if target_date:
        if ":" in target_date:
            start_date, end_date = target_date.split(":", 1)
            return start_date, end_date
        return target_date, target_date
    today = kolkata_today()
    yesterday = today - timedelta(days=1)
    return yesterday.isoformat(), today.isoformat()


def retrieve_for_intent(
    intent: str,
    nq: NormalizedQuery,
    entities: ExtractedEntities,
    effective: dict[str, Any],
    snap: DictionarySnapshot,
) -> dict[str, Any]:
    crop_id: Optional[int] = effective.get("crop_id")
    district_id: Optional[int] = effective.get("district_id")
    apmc_id: Optional[int] = effective.get("apmc_id")
    target_date: Optional[str] = effective.get("target_date")

    crop = snap.crops_by_id.get(crop_id) if crop_id else None
    district = snap.districts_by_id.get(district_id) if district_id else None
    apmc = snap.apmcs_by_id.get(apmc_id) if apmc_id else None

    today_str = kolkata_today().isoformat()
    start_date, end_date = _date_window(target_date)

    # 1. APMC-specific price
    if intent == "apmc_specific_price":
        if not apmc_id:
            return {"status": "needs_apmc", "crop": crop, "district": district}
        if not crop_id:
            return {"status": "needs_crop", "crop": None, "district": district, "apmc": apmc}
        with get_db() as conn:
            if district_id:
                rows = conn.execute(
                    """
                    SELECT p.*, c.name_kn AS crop_kn, c.name_en AS crop_en,
                           a.name_kn AS apmc_kn, a.name_en AS apmc_en,
                           d.name_kn AS district_kn, d.name_en AS district_en
                    FROM daily_crop_prices p
                    JOIN crops c ON c.id = p.crop_id
                    JOIN apmc_markets a ON a.id = p.apmc_id
                    JOIN districts d ON d.id = p.district_id
                    WHERE p.crop_id = ? AND p.apmc_id = ?
                      AND p.district_id = ?
                      AND p.price_date >= ? AND p.price_date <= ?
                    ORDER BY p.price_date DESC, p.updated_at DESC
                    """,
                    (crop_id, apmc_id, district_id, start_date, end_date),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT p.*, c.name_kn AS crop_kn, c.name_en AS crop_en,
                           a.name_kn AS apmc_kn, a.name_en AS apmc_en,
                           d.name_kn AS district_kn, d.name_en AS district_en
                    FROM daily_crop_prices p
                    JOIN crops c ON c.id = p.crop_id
                    JOIN apmc_markets a ON a.id = p.apmc_id
                    JOIN districts d ON d.id = p.district_id
                    WHERE p.crop_id = ? AND p.apmc_id = ?
                      AND p.price_date >= ? AND p.price_date <= ?
                    ORDER BY p.price_date DESC, p.updated_at DESC
                    """,
                    (crop_id, apmc_id, start_date, end_date),
                ).fetchall()
        return {
            "status": "ok" if rows else "unavailable",
            "records": [dict(r) for r in rows],
            "crop": crop,
            "district": district,
            "apmc": apmc,
            "target_date": target_date,
            "today_str": today_str,
        }

    # 2. Current crop price OR crop price by district (strictly district-scoped when district is resolved)
    if intent in ("current_crop_price", "crop_price_by_district"):
        explicit_district_asked = bool(entities.district or entities.my_district_requested)
        if not crop_id and (intent == "current_crop_price" and not explicit_district_asked):
            return {"status": "needs_crop", "crop": None, "district": district}
        if not crop_id and not district_id:
            return {"status": "needs_crop", "crop": None, "district": None}
        if not crop_id and district_id:
            # Show last 2 days (or requested date) prices in that district
            with get_db() as conn:
                rows = conn.execute(
                    """
                    SELECT p.*, c.name_kn AS crop_kn, c.name_en AS crop_en,
                           a.name_kn AS apmc_kn, a.name_en AS apmc_en,
                           d.name_kn AS district_kn, d.name_en AS district_en
                    FROM daily_crop_prices p
                    JOIN crops c ON c.id = p.crop_id
                    JOIN apmc_markets a ON a.id = p.apmc_id
                    JOIN districts d ON d.id = p.district_id
                    WHERE p.district_id = ?
                      AND p.price_date >= ? AND p.price_date <= ?
                    ORDER BY p.price_date DESC, c.is_popular DESC, p.modal_price DESC
                    LIMIT 10
                    """,
                    (district_id, start_date, end_date),
                ).fetchall()
            return {
                "status": "ok_district_summary" if rows else "unavailable",
                "records": [dict(r) for r in rows],
                "district": district,
                "target_date": target_date,
                "today_str": today_str,
            }

        highest_apmc_rec = None
        lowest_apmc_rec = None
        with get_db() as conn:
            if district_id:
                rows = conn.execute(
                    """
                    SELECT p.*, c.name_kn AS crop_kn, c.name_en AS crop_en,
                           a.name_kn AS apmc_kn, a.name_en AS apmc_en,
                           d.name_kn AS district_kn, d.name_en AS district_en
                    FROM daily_crop_prices p
                    JOIN crops c ON c.id = p.crop_id
                    JOIN apmc_markets a ON a.id = p.apmc_id
                    JOIN districts d ON d.id = p.district_id
                    WHERE p.crop_id = ? AND p.district_id = ?
                      AND p.price_date >= ? AND p.price_date <= ?
                    ORDER BY p.price_date DESC, p.modal_price DESC
                    """,
                    (crop_id, district_id, start_date, end_date),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT p.*, c.name_kn AS crop_kn, c.name_en AS crop_en,
                           a.name_kn AS apmc_kn, a.name_en AS apmc_en,
                           d.name_kn AS district_kn, d.name_en AS district_en
                    FROM daily_crop_prices p
                    JOIN crops c ON c.id = p.crop_id
                    JOIN apmc_markets a ON a.id = p.apmc_id
                    JOIN districts d ON d.id = p.district_id
                    WHERE p.crop_id = ?
                      AND p.price_date >= ? AND p.price_date <= ?
                    ORDER BY p.price_date DESC, p.modal_price DESC
                    LIMIT 10
                    """,
                    (crop_id, start_date, end_date),
                ).fetchall()

            # Requirement 3: When asking for a crop's price without specifying an APMC,
            # also fetch the highest and lowest available prices & APMCs for comparison.
            if rows and not apmc_id:
                hi_row = conn.execute(
                    """
                    SELECT p.*, c.name_kn AS crop_kn, c.name_en AS crop_en,
                           a.name_kn AS apmc_kn, a.name_en AS apmc_en,
                           d.name_kn AS district_kn, d.name_en AS district_en
                    FROM daily_crop_prices p
                    JOIN crops c ON c.id = p.crop_id
                    JOIN apmc_markets a ON a.id = p.apmc_id
                    JOIN districts d ON d.id = p.district_id
                    WHERE p.crop_id = ?
                      AND p.price_date >= ? AND p.price_date <= ?
                    ORDER BY p.modal_price DESC, p.price_date DESC
                    LIMIT 1
                    """,
                    (crop_id, start_date, end_date),
                ).fetchone()
                lo_row = conn.execute(
                    """
                    SELECT p.*, c.name_kn AS crop_kn, c.name_en AS crop_en,
                           a.name_kn AS apmc_kn, a.name_en AS apmc_en,
                           d.name_kn AS district_kn, d.name_en AS district_en
                    FROM daily_crop_prices p
                    JOIN crops c ON c.id = p.crop_id
                    JOIN apmc_markets a ON a.id = p.apmc_id
                    JOIN districts d ON d.id = p.district_id
                    WHERE p.crop_id = ?
                      AND p.price_date >= ? AND p.price_date <= ?
                    ORDER BY p.modal_price ASC, p.price_date DESC
                    LIMIT 1
                    """,
                    (crop_id, start_date, end_date),
                ).fetchone()
                highest_apmc_rec = dict(hi_row) if hi_row else None
                lowest_apmc_rec = dict(lo_row) if lo_row else None

        return {
            "status": "ok" if rows else "unavailable",
            "records": [dict(r) for r in rows],
            "highest_apmc_record": highest_apmc_rec,
            "lowest_apmc_record": lowest_apmc_rec,
            "crop": crop,
            "district": district,
            "target_date": target_date,
            "today_str": today_str,
        }

    # 3. Historical crop price
    if intent == "historical_crop_price":
        if not crop_id:
            return {"status": "needs_crop", "crop": None, "district": district}
        hist = get_crop_price_history(crop_id=crop_id, district_id=district_id, apmc_id=apmc_id, limit=12)
        hist_records = hist["latest_first"]
        if target_date:
            if ":" in target_date:
                start_date, end_date = target_date.split(":", 1)
                hist_records = [
                    r for r in hist_records
                    if start_date <= r["price_date"] <= end_date
                ]
            else:
                hist_records = [r for r in hist_records if r["price_date"] == target_date]
        return {
            "status": "ok" if hist_records else "unavailable",
            "records": hist_records,
            "movement": None if target_date else hist["movement"],
            "crop": crop,
            "district": district,
            "target_date": target_date,
            "today_str": today_str,
        }

    # 4. Highest / Lowest market price
    if intent in ("highest_market_price", "lowest_market_price"):
        order = "DESC" if intent == "highest_market_price" else "ASC"
        with get_db() as conn:
            if crop_id:
                rows = conn.execute(
                    f"""
                    SELECT p.*, c.name_kn AS crop_kn, c.name_en AS crop_en,
                           a.name_kn AS apmc_kn, a.name_en AS apmc_en,
                           d.name_kn AS district_kn, d.name_en AS district_en
                    FROM daily_crop_prices p
                    JOIN crops c ON c.id = p.crop_id
                    JOIN apmc_markets a ON a.id = p.apmc_id
                    JOIN districts d ON d.id = p.district_id
                    WHERE p.crop_id = ?
                      AND p.price_date = (
                          SELECT MAX(p2.price_date)
                          FROM daily_crop_prices p2
                          WHERE p2.crop_id = p.crop_id AND p2.apmc_id = p.apmc_id
                      )
                    ORDER BY p.modal_price {order}
                    LIMIT 5
                    """,
                    (crop_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    f"""
                    SELECT p.*, c.name_kn AS crop_kn, c.name_en AS crop_en,
                           a.name_kn AS apmc_kn, a.name_en AS apmc_en,
                           d.name_kn AS district_kn, d.name_en AS district_en
                    FROM daily_crop_prices p
                    JOIN crops c ON c.id = p.crop_id
                    JOIN apmc_markets a ON a.id = p.apmc_id
                    JOIN districts d ON d.id = p.district_id
                    WHERE p.price_date = (
                        SELECT MAX(p2.price_date) FROM daily_crop_prices p2
                        WHERE p2.crop_id = p.crop_id AND p2.apmc_id = p.apmc_id
                    )
                    ORDER BY p.modal_price {order}
                    LIMIT 5
                    """
                ).fetchall()
        return {
            "status": "ok" if rows else "unavailable",
            "records": [dict(r) for r in rows],
            "crop": crop,
            "today_str": today_str,
        }

    # 5. Compare crop prices across APMC markets
    if intent == "compare_crop_prices":
        if not crop_id:
            return {"status": "needs_crop", "crop": None}
        if target_date and ":" in target_date:
            start_date, end_date = target_date.split(":", 1)
            district_clause = " AND p.district_id = ?" if district_id else ""
            params: tuple[Any, ...] = (crop_id, start_date, end_date)
            if district_id:
                params += (district_id,)
            with get_db() as conn:
                rows = conn.execute(
                    f"""
                    SELECT p.*, c.name_kn AS crop_kn, c.name_en AS crop_en,
                           a.name_kn AS apmc_kn, a.name_en AS apmc_en,
                           d.name_kn AS district_kn, d.name_en AS district_en
                    FROM daily_crop_prices p
                    JOIN crops c ON c.id = p.crop_id
                    JOIN apmc_markets a ON a.id = p.apmc_id
                    JOIN districts d ON d.id = p.district_id
                    WHERE p.crop_id = ? AND p.price_date >= ? AND p.price_date <= ?
                    {district_clause}
                    ORDER BY p.price_date DESC, p.modal_price DESC
                    """,
                    params,
                ).fetchall()
            return {
                "status": "ok" if rows else "unavailable",
                "temporal_comparison": [dict(r) for r in rows],
                "crop": crop,
                "district": district,
                "target_date": target_date,
            }
        comp = compare_crop_across_apmcs(crop_id=crop_id, target_date=target_date)
        return {
            "status": "ok" if comp["markets"] else "unavailable",
            "comparison": comp,
            "crop": crop,
        }

    # 6. Crop information & agricultural guides
    if intent == "crop_information":
        with get_db() as conn:
            clauses = ["1=1"]
            params = []
            if crop_id:
                clauses.append("(ai.crop_id = ? OR ai.crop_id IS NULL)")
                params.append(crop_id)
            if entities.agri_category:
                clauses.append("ai.category = ?")
                params.append(entities.agri_category)

            rows = conn.execute(
                f"""
                SELECT ai.*, c.name_kn AS crop_kn, c.name_en AS crop_en
                FROM agricultural_info ai
                LEFT JOIN crops c ON c.id = ai.crop_id
                WHERE {' AND '.join(clauses)}
                ORDER BY CASE WHEN ai.crop_id = ? THEN 0 ELSE 1 END, ai.id ASC
                LIMIT 4
                """,
                (*params, crop_id or -1),
            ).fetchall()

            # Fallback keyword search if specific crop+category combination yielded nothing
            if not rows and crop_id:
                rows = conn.execute(
                    """
                    SELECT ai.*, c.name_kn AS crop_kn, c.name_en AS crop_en
                    FROM agricultural_info ai
                    LEFT JOIN crops c ON c.id = ai.crop_id
                    WHERE ai.crop_id = ?
                    ORDER BY ai.id ASC LIMIT 3
                    """,
                    (crop_id,),
                ).fetchall()

        return {
            "status": "ok" if (rows or crop) else "unavailable",
            "guides": [dict(r) for r in rows],
            "crop": crop,
            "category": entities.agri_category,
        }

    # 7. Agricultural FAQ
    if intent == "agricultural_faq":
        tokens = [t for t in nq.stemmed_tokens + nq.tokens if len(t) >= 2]
        with get_db() as conn:
            all_faqs = conn.execute(
                """
                SELECT f.*, c.name_kn AS crop_kn
                FROM agricultural_faqs f
                LEFT JOIN crops c ON c.id = f.crop_id
                ORDER BY f.id ASC
                """
            ).fetchall()
        scored: list[tuple[int, dict[str, Any]]] = []
        for row in all_faqs:
            d_row = dict(row)
            hay = f"{d_row['question_kn']} {d_row['question_en']} {d_row['keywords']}".lower()
            hits = sum(1 for tok in tokens if tok in hay)
            if crop_id and d_row.get("crop_id") == crop_id:
                hits += 2
            if hits > 0:
                scored.append((hits, d_row))
        scored.sort(key=lambda x: x[0], reverse=True)
        matched = [item[1] for item in scored[:3]]
        return {
            "status": "ok" if matched else "fallback_list",
            "faqs": matched or [dict(r) for r in all_faqs[:3]],
        }

    # 8. Government schemes & policies
    if intent == "government_scheme":
        with get_db() as conn:
            schemes = [dict(r) for r in conn.execute("SELECT * FROM government_schemes WHERE is_active = 1 ORDER BY id ASC").fetchall()]
            policies = [dict(r) for r in conn.execute("SELECT * FROM government_policies WHERE is_active = 1 ORDER BY id ASC").fetchall()]

        if entities.scheme_keywords:
            filtered = []
            for s in schemes:
                hay = f"{s['name_kn']} {s['name_en']} {s['description_kn']} {s['category']}".lower()
                if any(kw in hay for kw in entities.scheme_keywords):
                    filtered.append(s)
            if filtered:
                schemes = filtered
        return {
            "status": "ok" if (schemes or policies) else "unavailable",
            "schemes": schemes[:4],
            "policies": policies[:2],
        }

    # 9. Market information
    if intent == "market_information":
        with get_db() as conn:
            if apmc_id:
                rows = conn.execute(
                    """
                    SELECT a.*, d.name_kn AS district_kn, d.name_en AS district_en
                    FROM apmc_markets a JOIN districts d ON d.id = a.district_id
                    WHERE a.id = ?
                    """,
                    (apmc_id,),
                ).fetchall()
            elif district_id:
                rows = conn.execute(
                    """
                    SELECT a.*, d.name_kn AS district_kn, d.name_en AS district_en
                    FROM apmc_markets a JOIN districts d ON d.id = a.district_id
                    WHERE a.district_id = ?
                    ORDER BY a.name_en ASC
                    """,
                    (district_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT a.*, d.name_kn AS district_kn, d.name_en AS district_en
                    FROM apmc_markets a JOIN districts d ON d.id = a.district_id
                    ORDER BY d.name_en ASC LIMIT 6
                    """
                ).fetchall()
        return {
            "status": "ok" if rows else "unavailable",
            "markets": [dict(r) for r in rows],
            "district": district,
        }

    # 10. Help & navigation
    return {"status": "ok", "district": district}
