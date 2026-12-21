"""Farmer profile, dashboard insights, and activity tracking services."""

from __future__ import annotations

from typing import Any, Optional

from database.db import get_db


def register_or_login_farmer(name: str, mobile: str, district_id: int) -> dict[str, Any]:
    """
    Create or update farmer profile using Name, Mobile Number, and District.
    Note: Simple profile login for demo; production deployment should add OTP verification.
    """
    with get_db() as conn:
        dist = conn.execute("SELECT id FROM districts WHERE id = ?", (district_id,)).fetchone()
        if not dist:
            raise ValueError("ಆಯ್ಕೆ ಮಾಡಿದ ಜಿಲ್ಲೆ ಮಾನ್ಯವಾಗಿಲ್ಲ (Selected district is invalid).")

        existing = conn.execute("SELECT * FROM farmers WHERE mobile = ?", (mobile,)).fetchone()
        if existing:
            conn.execute(
                """
                UPDATE farmers
                SET name = ?, district_id = ?, last_login_at = datetime('now', 'localtime')
                WHERE id = ?
                """,
                (name, district_id, existing["id"]),
            )
            farmer_id = existing["id"]
        else:
            cur = conn.execute(
                """
                INSERT INTO farmers (name, mobile, district_id, accessibility_mode)
                VALUES (?, ?, ?, 0)
                """,
                (name, mobile, district_id),
            )
            farmer_id = cur.lastrowid

        row = conn.execute(
            """
            SELECT f.id, f.name, f.mobile, f.district_id, f.accessibility_mode,
                   d.name_en AS district_name_en, d.name_kn AS district_name_kn, d.code AS district_code
            FROM farmers f
            JOIN districts d ON d.id = f.district_id
            WHERE f.id = ?
            """,
            (farmer_id,),
        ).fetchone()

    log_farmer_activity(int(farmer_id), "login", "district", district_id, f"District ID {district_id}")
    return dict(row)


def update_farmer_district(farmer_id: int, district_id: int) -> Optional[dict[str, Any]]:
    with get_db() as conn:
        dist = conn.execute("SELECT id FROM districts WHERE id = ?", (district_id,)).fetchone()
        if not dist:
            return None
        conn.execute(
            "UPDATE farmers SET district_id = ? WHERE id = ?",
            (district_id, farmer_id),
        )
        row = conn.execute(
            """
            SELECT f.id, f.name, f.mobile, f.district_id, f.accessibility_mode,
                   d.name_en AS district_name_en, d.name_kn AS district_name_kn
            FROM farmers f
            JOIN districts d ON d.id = f.district_id
            WHERE f.id = ?
            """,
            (farmer_id,),
        ).fetchone()
    log_farmer_activity(farmer_id, "switch_district", "district", district_id, "")
    return dict(row) if row else None


def set_farmer_accessibility(farmer_id: int, enabled: bool) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE farmers SET accessibility_mode = ? WHERE id = ?",
            (1 if enabled else 0, farmer_id),
        )


def log_farmer_activity(
    farmer_id: int,
    action_type: str,
    entity_type: str = "",
    entity_id: Optional[int] = None,
    detail: str = "",
) -> None:
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO farmer_activity_logs (farmer_id, action_type, entity_type, entity_id, detail)
            VALUES (?, ?, ?, ?, ?)
            """,
            (farmer_id, action_type, entity_type, entity_id, detail[:250]),
        )


def get_recent_conversations(farmer_id: int, limit: int = 8) -> list[dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, user_query_raw, detected_intent, response_text_kn, latency_ms, was_voice, created_at
            FROM assistant_conversations
            WHERE farmer_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (farmer_id, limit),
        ).fetchall()
    return [dict(r) for r in rows]


def get_farmer_insights(farmer_id: int, district_id: int) -> dict[str, Any]:
    """Privacy-preserving insights: popular searches, compared crops, recent updates, viewed crops."""
    with get_db() as conn:
        frequent_intents = conn.execute(
            """
            SELECT detected_intent, COUNT(*) AS cnt
            FROM assistant_conversations
            GROUP BY detected_intent
            ORDER BY cnt DESC
            LIMIT 4
            """
        ).fetchall()

        most_compared = conn.execute(
            """
            SELECT c.id, c.name_kn, c.name_en, COUNT(*) AS views
            FROM farmer_activity_logs l
            JOIN crops c ON c.id = l.entity_id
            WHERE l.action_type = 'compare_crop' AND l.entity_type = 'crop'
            GROUP BY c.id
            ORDER BY views DESC
            LIMIT 4
            """
        ).fetchall()

        recently_viewed_crops = conn.execute(
            """
            SELECT DISTINCT c.id, c.name_kn, c.name_en, c.image_path, MAX(l.created_at) AS viewed_at
            FROM farmer_activity_logs l
            JOIN crops c ON c.id = l.entity_id
            WHERE l.farmer_id = ? AND l.action_type = 'view_crop' AND l.entity_type = 'crop'
            GROUP BY c.id
            ORDER BY viewed_at DESC
            LIMIT 4
            """,
            (farmer_id,),
        ).fetchall()

        recent_price_updates = conn.execute(
            """
            SELECT p.modal_price, p.price_date, p.updated_at, c.name_kn AS crop_kn, a.name_kn AS apmc_kn
            FROM daily_crop_prices p
            JOIN crops c ON c.id = p.crop_id
            JOIN apmc_markets a ON a.id = p.apmc_id
            WHERE p.district_id = ?
            ORDER BY p.updated_at DESC
            LIMIT 5
            """,
            (district_id,),
        ).fetchall()

    return {
        "frequent_intents": [dict(r) for r in frequent_intents],
        "most_compared_crops": [dict(r) for r in most_compared],
        "recently_viewed_crops": [dict(r) for r in recently_viewed_crops],
        "recent_price_updates": [dict(r) for r in recent_price_updates],
    }
