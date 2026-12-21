"""
In-app Price Alert management and threshold evaluation.
Evaluated immediately when an admin adds or updates a crop price.
Note: In-app alerts only; no external SMS/WhatsApp claim is made.
"""

from __future__ import annotations

from typing import Any, Optional

from database.db import get_db


def create_price_alert(
    farmer_id: int,
    crop_id: int,
    target_modal_price: float,
    apmc_id: Optional[int] = None,
    district_id: Optional[int] = None,
) -> int:
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO price_alerts (farmer_id, crop_id, apmc_id, district_id, target_modal_price, is_active)
            VALUES (?, ?, ?, ?, ?, 1)
            """,
            (farmer_id, crop_id, apmc_id, district_id, target_modal_price),
        )
        alert_id = cur.lastrowid

    # Check if latest existing price already meets threshold
    evaluate_alerts_for_crop(crop_id=crop_id)
    return int(alert_id)


def evaluate_alerts_for_crop(
    crop_id: int,
    apmc_id: Optional[int] = None,
    district_id: Optional[int] = None,
    modal_price: Optional[float] = None,
    price_date: Optional[str] = None,
) -> int:
    """Evaluate active price alerts for a crop and create in-app notifications if reached."""
    triggered_now = 0
    with get_db() as conn:
        alerts = conn.execute(
            """
            SELECT pa.*, c.name_kn AS crop_kn, c.name_en AS crop_en
            FROM price_alerts pa
            JOIN crops c ON c.id = pa.crop_id
            WHERE pa.crop_id = ? AND pa.is_active = 1
            """,
            (crop_id,),
        ).fetchall()

        for alert in alerts:
            matched_price = None
            matched_date = price_date
            matched_apmc_kn = ""

            if modal_price is not None and apmc_id is not None and price_date is not None:
                if alert["apmc_id"] and alert["apmc_id"] != apmc_id:
                    continue
                if alert["district_id"] and district_id and alert["district_id"] != district_id:
                    continue
                if modal_price >= alert["target_modal_price"]:
                    matched_price = modal_price
                    apmc_row = conn.execute(
                        "SELECT name_kn FROM apmc_markets WHERE id = ?", (apmc_id,)
                    ).fetchone()
                    matched_apmc_kn = apmc_row["name_kn"] if apmc_row else ""
            else:
                # Look up latest price matching alert scope
                params: list[Any] = [crop_id]
                where_extra = ""
                if alert["apmc_id"]:
                    where_extra += " AND p.apmc_id = ?"
                    params.append(alert["apmc_id"])
                elif alert["district_id"]:
                    where_extra += " AND p.district_id = ?"
                    params.append(alert["district_id"])
                row = conn.execute(
                    f"""
                    SELECT p.modal_price, p.price_date, a.name_kn AS apmc_kn
                    FROM daily_crop_prices p
                    JOIN apmc_markets a ON a.id = p.apmc_id
                    WHERE p.crop_id = ? {where_extra}
                    ORDER BY p.price_date DESC, p.modal_price DESC
                    LIMIT 1
                    """,
                    tuple(params),
                ).fetchone()
                if row and row["modal_price"] >= alert["target_modal_price"]:
                    matched_price = row["modal_price"]
                    matched_date = row["price_date"]
                    matched_apmc_kn = row["apmc_kn"]

            if matched_price is not None and matched_date is not None:
                # Avoid duplicate notification for same alert + date + price
                dup = conn.execute(
                    """
                    SELECT id FROM alert_notifications
                    WHERE alert_id = ? AND price_date = ? AND actual_price = ?
                    """,
                    (alert["id"], matched_date, matched_price),
                ).fetchone()
                if not dup:
                    msg_kn = (
                        f"ಬೆಲೆ ಎಚ್ಚರಿಕೆ: {alert['crop_kn']} ({alert['crop_en']}) ದರವು "
                        f"{matched_apmc_kn} ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ₹{matched_price:,.0f}/ಕ್ವಿಂಟಾಲ್ ತಲುಪಿದೆ "
                        f"(ನಿಮ್ಮ ಗುರಿ: ₹{alert['target_modal_price']:,.0f}, ದಿನಾಂಕ: {matched_date})."
                    )
                    conn.execute(
                        """
                        INSERT INTO alert_notifications
                            (alert_id, farmer_id, message_kn, actual_price, target_price, price_date, is_read)
                        VALUES (?, ?, ?, ?, ?, ?, 0)
                        """,
                        (alert["id"], alert["farmer_id"], msg_kn, matched_price, alert["target_modal_price"], matched_date),
                    )
                    conn.execute(
                        """
                        UPDATE price_alerts
                        SET triggered_count = triggered_count + 1,
                            last_triggered_at = datetime('now', 'localtime'),
                            last_triggered_price = ?
                        WHERE id = ?
                        """,
                        (matched_price, alert["id"]),
                    )
                    triggered_now += 1
    return triggered_now


def get_farmer_alerts_and_notifications(farmer_id: int) -> dict[str, Any]:
    with get_db() as conn:
        alerts = conn.execute(
            """
            SELECT pa.*, c.name_kn AS crop_kn, c.name_en AS crop_en,
                   d.name_kn AS district_kn, a.name_kn AS apmc_kn
            FROM price_alerts pa
            JOIN crops c ON c.id = pa.crop_id
            LEFT JOIN districts d ON d.id = pa.district_id
            LEFT JOIN apmc_markets a ON a.id = pa.apmc_id
            WHERE pa.farmer_id = ?
            ORDER BY pa.created_at DESC
            """,
            (farmer_id,),
        ).fetchall()

        notifications = conn.execute(
            """
            SELECT * FROM alert_notifications
            WHERE farmer_id = ?
            ORDER BY is_read ASC, created_at DESC
            LIMIT 25
            """,
            (farmer_id,),
        ).fetchall()

        unread_count = conn.execute(
            "SELECT COUNT(*) FROM alert_notifications WHERE farmer_id = ? AND is_read = 0",
            (farmer_id,),
        ).fetchone()[0]

    return {
        "alerts": [dict(r) for r in alerts],
        "notifications": [dict(r) for r in notifications],
        "unread_count": int(unread_count),
    }


def mark_notifications_read(farmer_id: int) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE alert_notifications SET is_read = 1 WHERE farmer_id = ? AND is_read = 0",
            (farmer_id,),
        )


def delete_price_alert(farmer_id: int, alert_id: int) -> bool:
    with get_db() as conn:
        cur = conn.execute(
            "DELETE FROM price_alerts WHERE id = ? AND farmer_id = ?",
            (alert_id, farmer_id),
        )
        return cur.rowcount > 0
