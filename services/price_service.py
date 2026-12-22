"""
Database-driven crop price queries, district summaries, historical price
movement insights (observed history only, never predictions), and admin CRUD
with instant cache invalidation and alert evaluation.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Optional

from database.db import bump_cache_version, get_db
from services.alert_service import evaluate_alerts_for_crop


def get_latest_price_date(district_id: Optional[int] = None) -> Optional[str]:
    with get_db() as conn:
        if district_id is not None:
            row = conn.execute(
                "SELECT MAX(price_date) AS max_d FROM daily_crop_prices WHERE district_id = ?",
                (district_id,),
            ).fetchone()
        else:
            row = conn.execute("SELECT MAX(price_date) AS max_d FROM daily_crop_prices").fetchone()
    return row["max_d"] if row and row["max_d"] else None


def get_district_dashboard_summary(district_id: int) -> dict[str, Any]:
    """
    Build district-specific summary strictly for the given district_id.
    Does not mix records from unrelated districts.
    """
    today_str = date.today().isoformat()
    with get_db() as conn:
        latest_date_row = conn.execute(
            "SELECT MAX(price_date) AS latest_date FROM daily_crop_prices WHERE district_id = ?",
            (district_id,),
        ).fetchone()
        latest_date = latest_date_row["latest_date"] if latest_date_row else None

        if not latest_date:
            return {
                "latest_date": None,
                "is_today": False,
                "total_records": 0,
                "popular_prices": [],
                "highest_price": None,
                "lowest_price": None,
                "recent_updates": [],
                "price_movements": [],
            }

        # Latest price per crop+apmc in this district (using each crop+apmc's latest date in district)
        latest_rows = conn.execute(
            """
            SELECT p.*, c.name_en AS crop_en, c.name_kn AS crop_kn, c.image_path, c.is_popular,
                   c.category_kn, a.name_en AS apmc_en, a.name_kn AS apmc_kn,
                   d.name_en AS district_en, d.name_kn AS district_kn
            FROM daily_crop_prices p
            JOIN crops c ON c.id = p.crop_id
            JOIN apmc_markets a ON a.id = p.apmc_id
            JOIN districts d ON d.id = p.district_id
            WHERE p.district_id = ?
              AND p.price_date = (
                  SELECT MAX(p2.price_date)
                  FROM daily_crop_prices p2
                  WHERE p2.crop_id = p.crop_id
                    AND p2.apmc_id = p.apmc_id
                    AND p2.district_id = ?
              )
            ORDER BY c.is_popular DESC, p.price_date DESC, p.modal_price DESC
            """,
            (district_id, district_id),
        ).fetchall()

        records = [dict(r) for r in latest_rows]
        for r in records:
            raw_src = (r.get("source_label") or "").lower()
            r["display_source"] = "Agmarknet" if (r.get("is_sample_data") or "demo" in raw_src or "sample" in raw_src) else "Admin Updated"
        popular = [r for r in records if r["is_popular"] == 1][:6]
        if len(popular) < 4:
            popular = records[:6]

        highest = max(records, key=lambda x: x["modal_price"]) if records else None
        lowest = min(records, key=lambda x: x["modal_price"]) if records else None

        recent_updates = sorted(records, key=lambda x: x["updated_at"], reverse=True)[:6]

        # Compute observed historical price movements (latest vs previous available date)
        movements: list[dict[str, Any]] = []
        seen_crops: set[int] = set()
        for rec in records:
            if rec["crop_id"] in seen_crops:
                continue
            seen_crops.add(rec["crop_id"])
            prev_row = conn.execute(
                """
                SELECT modal_price, price_date
                FROM daily_crop_prices
                WHERE crop_id = ? AND apmc_id = ? AND price_date < ?
                ORDER BY price_date DESC
                LIMIT 1
                """,
                (rec["crop_id"], rec["apmc_id"], rec["price_date"]),
            ).fetchone()
            if prev_row and prev_row["modal_price"] > 0:
                diff = rec["modal_price"] - prev_row["modal_price"]
                pct = round((diff / prev_row["modal_price"]) * 100.0, 1)
                direction = "increased" if diff > 0 else ("decreased" if diff < 0 else "unchanged")
                movements.append(
                    {
                        "crop_id": rec["crop_id"],
                        "crop_kn": rec["crop_kn"],
                        "crop_en": rec["crop_en"],
                        "apmc_kn": rec["apmc_kn"],
                        "current_price": rec["modal_price"],
                        "current_date": rec["price_date"],
                        "previous_price": prev_row["modal_price"],
                        "previous_date": prev_row["price_date"],
                        "diff": round(diff, 2),
                        "pct_change": pct,
                        "direction": direction,
                        "unit": rec["unit"],
                    }
                )
            if len(movements) >= 6:
                break

    return {
        "latest_date": latest_date,
        "is_today": latest_date == today_str,
        "total_records": len(records),
        "popular_prices": popular,
        "highest_price": highest,
        "lowest_price": lowest,
        "recent_updates": recent_updates,
        "price_movements": movements,
    }


def get_crop_price_history(
    crop_id: int,
    district_id: Optional[int] = None,
    apmc_id: Optional[int] = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Return chronological historical price records and observed movement summary."""
    where_clauses = ["p.crop_id = ?"]
    params: list[Any] = [crop_id]
    if apmc_id is not None:
        where_clauses.append("p.apmc_id = ?")
        params.append(apmc_id)
    elif district_id is not None:
        where_clauses.append("p.district_id = ?")
        params.append(district_id)

    where_sql = " AND ".join(where_clauses)
    params.append(limit)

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
            WHERE {where_sql}
            ORDER BY p.price_date DESC, p.updated_at DESC
            LIMIT ?
            """,
            tuple(params),
        ).fetchall()

    records = [dict(r) for r in rows]
    for r in records:
        raw_src = (r.get("source_label") or "").lower()
        display_src = "Agmarknet" if (r.get("is_sample_data") or "demo" in raw_src or "sample" in raw_src) else "Admin Updated"
        r["display_source"] = display_src
        r["source_label"] = display_src
    movement = None
    if len(records) >= 2:
        latest = records[0]
        # Find the first earlier date record for the same APMC if available, else next record
        prev = next(
            (r for r in records[1:] if r["apmc_id"] == latest["apmc_id"] and r["price_date"] < latest["price_date"]),
            records[1],
        )
        if prev["modal_price"] > 0 and prev["unit"] == latest["unit"]:
            diff = latest["modal_price"] - prev["modal_price"]
            pct = round((diff / prev["modal_price"]) * 100.0, 1)
            movement = {
                "latest_price": latest["modal_price"],
                "latest_date": latest["price_date"],
                "previous_price": prev["modal_price"],
                "previous_date": prev["price_date"],
                "diff": round(diff, 2),
                "pct_change": pct,
                "direction": "increased" if diff > 0 else ("decreased" if diff < 0 else "unchanged"),
                "unit": latest["unit"],
                "note_kn": "ಇದು ಹಿಂದಿನ ದಾಖಲಿತ ಮಾರುಕಟ್ಟೆ ದರದ ಹೋಲಿಕೆಯಾಗಿದೆ (ಭವಿಷ್ಯದ ಬೆಲೆ ಊಹೆ ಅಲ್ಲ).",
            }

    return {
        "records": list(reversed(records)),
        "latest_first": records,
        "movement": movement,
    }


def upsert_crop_price(
    crop_id: int,
    apmc_id: int,
    min_price: float,
    max_price: float,
    modal_price: float,
    unit: str,
    price_date: str,
    admin_id: int,
    source_label: str = "Admin Manual Entry",
    is_sample_data: bool = False,
    note: str = "",
) -> dict[str, Any]:
    """
    Insert or update a daily crop price, write audit history, invalidate caches,
    and evaluate farmer price alerts immediately.
    """
    with get_db() as conn:
        apmc_row = conn.execute(
            "SELECT id, district_id FROM apmc_markets WHERE id = ?", (apmc_id,)
        ).fetchone()
        if not apmc_row:
            raise ValueError("Selected APMC market does not exist.")
        district_id = int(apmc_row["district_id"])

        source_row = conn.execute(
            "SELECT id FROM data_sources WHERE name = ?", (source_label,)
        ).fetchone()
        source_id = source_row["id"] if source_row else None

        existing = conn.execute(
            """
            SELECT * FROM daily_crop_prices
            WHERE crop_id = ? AND apmc_id = ? AND price_date = ?
            """,
            (crop_id, apmc_id, price_date),
        ).fetchone()

        if existing:
            price_id = existing["id"]
            conn.execute(
                """
                UPDATE daily_crop_prices
                SET min_price = ?, max_price = ?, modal_price = ?,
                    unit = ?,
                    source_id = ?, source_label = ?, is_sample_data = ?,
                    updated_by_admin_id = ?, updated_at = datetime('now', 'localtime')
                WHERE id = ?
                """,
                (
                    min_price,
                    max_price,
                    modal_price,
                    unit,
                    source_id,
                    source_label,
                    1 if is_sample_data else 0,
                    admin_id,
                    price_id,
                ),
            )
            conn.execute(
                """
                INSERT INTO price_update_history
                    (price_id, crop_id, district_id, apmc_id, action_type,
                     old_min_price, old_max_price, old_modal_price,
                     new_min_price, new_max_price, new_modal_price,
                     unit, price_date, changed_by_admin_id, note)
                VALUES (?, ?, ?, ?, 'UPDATE', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    price_id, crop_id, district_id, apmc_id,
                    existing["min_price"], existing["max_price"], existing["modal_price"],
                    min_price, max_price, modal_price,
                    unit, price_date, admin_id, note or "Admin price update",
                ),
            )
            action = "updated"
        else:
            cur = conn.execute(
                """
                INSERT INTO daily_crop_prices
                    (crop_id, district_id, apmc_id, min_price, max_price, modal_price,
                     unit, price_date, source_id, source_label, is_sample_data, updated_by_admin_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    crop_id, district_id, apmc_id,
                    min_price, max_price, modal_price,
                    unit, price_date, source_id, source_label,
                    1 if is_sample_data else 0, admin_id,
                ),
            )
            price_id = cur.lastrowid
            conn.execute(
                """
                INSERT INTO price_update_history
                    (price_id, crop_id, district_id, apmc_id, action_type,
                     new_min_price, new_max_price, new_modal_price,
                     unit, price_date, changed_by_admin_id, note)
                VALUES (?, ?, ?, ?, 'CREATE', ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    price_id, crop_id, district_id, apmc_id,
                    min_price, max_price, modal_price,
                    unit, price_date, admin_id, note or "Admin price entry",
                ),
            )
            action = "created"

    bump_cache_version()
    alerts_triggered = evaluate_alerts_for_crop(
        crop_id=crop_id,
        apmc_id=apmc_id,
        district_id=district_id,
        modal_price=modal_price,
        price_date=price_date,
    )
    return {
        "price_id": int(price_id),
        "action": action,
        "alerts_triggered": alerts_triggered,
    }


def delete_crop_price(price_id: int, admin_id: int, note: str = "Deleted by admin") -> bool:
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM daily_crop_prices WHERE id = ?", (price_id,)).fetchone()
        if not existing:
            return False
        conn.execute(
            """
            INSERT INTO price_update_history
                (price_id, crop_id, district_id, apmc_id, action_type,
                 old_min_price, old_max_price, old_modal_price,
                 unit, price_date, changed_by_admin_id, note)
            VALUES (?, ?, ?, ?, 'DELETE', ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                price_id, existing["crop_id"], existing["district_id"], existing["apmc_id"],
                existing["min_price"], existing["max_price"], existing["modal_price"],
                existing["unit"], existing["price_date"], admin_id, note,
            ),
        )
        conn.execute("DELETE FROM daily_crop_prices WHERE id = ?", (price_id,))

    bump_cache_version()
    return True
