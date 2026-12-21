"""
Smart APMC Market Price Comparison Service.
Compares the same crop across APMC markets, highlights highest & lowest modal prices,
flags date or unit differences explicitly, and includes transport/selling cost advice.
"""

from __future__ import annotations

from typing import Any, Optional

from database.db import get_db

TRANSPORT_DISCLAIMER_KN = (
    "ಗಮನಿಸಿ: ಅತಿ ಹೆಚ್ಚು ಮಾರುಕಟ್ಟೆ ಬೆಲೆ ಇರುವ ಎಪಿಎಂಸಿಗೆ ಸಾಗಾಣಿಕೆ ವೆಚ್ಚ, ಹಮಾಲಿ ಮತ್ತು ಮಾರುಕಟ್ಟೆ "
    "ಶುಲ್ಕವನ್ನು ಕಳೆದ ನಂತರ ನಿವ್ವಳ ಲಾಭವು ಕಡಿಮೆಯಾಗಬಹುದು. ಸಾಗಾಣಿಕೆ ವೆಚ್ಚವನ್ನು ಲೆಕ್ಕಹಾಕಿ ನಿರ್ಧರಿಸಿ."
)
TRANSPORT_DISCLAIMER_EN = (
    "Note: The highest APMC modal price does not automatically guarantee higher net profit after "
    "accounting for transport distance, loading/unloading, and commission fees."
)


def compare_crop_across_apmcs(
    crop_id: int,
    target_date: Optional[str] = None,
    district_id: Optional[int] = None,
) -> dict[str, Any]:
    with get_db() as conn:
        crop_row = conn.execute("SELECT * FROM crops WHERE id = ?", (crop_id,)).fetchone()
        if not crop_row:
            return {"crop": None, "markets": [], "summary": None}

        params: list[Any] = [crop_id]
        district_filter = ""
        if district_id is not None:
            district_filter = " AND p.district_id = ?"
            params.append(district_id)

        if target_date:
            rows = conn.execute(
                f"""
                SELECT p.*, c.name_en AS crop_en, c.name_kn AS crop_kn,
                       a.name_en AS apmc_en, a.name_kn AS apmc_kn, a.code AS apmc_code,
                       d.name_en AS district_en, d.name_kn AS district_kn
                FROM daily_crop_prices p
                JOIN crops c ON c.id = p.crop_id
                JOIN apmc_markets a ON a.id = p.apmc_id
                JOIN districts d ON d.id = p.district_id
                WHERE p.crop_id = ? AND p.price_date = ? {district_filter}
                ORDER BY p.modal_price DESC
                """,
                (crop_id, target_date, *([district_id] if district_id is not None else [])),
            ).fetchall()
        else:
            # Fetch each APMC's latest available price for this crop
            rows = conn.execute(
                f"""
                SELECT p.*, c.name_en AS crop_en, c.name_kn AS crop_kn,
                       a.name_en AS apmc_en, a.name_kn AS apmc_kn, a.code AS apmc_code,
                       d.name_en AS district_en, d.name_kn AS district_kn
                FROM daily_crop_prices p
                JOIN crops c ON c.id = p.crop_id
                JOIN apmc_markets a ON a.id = p.apmc_id
                JOIN districts d ON d.id = p.district_id
                WHERE p.crop_id = ? {district_filter}
                  AND p.price_date = (
                      SELECT MAX(p2.price_date)
                      FROM daily_crop_prices p2
                      WHERE p2.crop_id = p.crop_id AND p2.apmc_id = p.apmc_id
                  )
                ORDER BY p.modal_price DESC
                """,
                tuple(params),
            ).fetchall()

    markets = [dict(r) for r in rows]
    if not markets:
        return {
            "crop": dict(crop_row),
            "markets": [],
            "summary": None,
            "disclaimer_kn": TRANSPORT_DISCLAIMER_KN,
            "disclaimer_en": TRANSPORT_DISCLAIMER_EN,
        }

    units = sorted({m["unit"] for m in markets})
    dates = sorted({m["price_date"] for m in markets})
    has_mixed_units = len(units) > 1
    has_mixed_dates = len(dates) > 1

    # Only compute spread across compatible dominant unit
    primary_unit = markets[0]["unit"]
    comparable = [m for m in markets if m["unit"] == primary_unit]
    highest = max(comparable, key=lambda x: x["modal_price"])
    lowest = min(comparable, key=lambda x: x["modal_price"])
    spread = round(highest["modal_price"] - lowest["modal_price"], 2)

    for m in markets:
        m["is_highest"] = (m["id"] == highest["id"])
        m["is_lowest"] = (m["id"] == lowest["id"])
        raw_src = (m.get("source_label") or "").lower()
        display_src = "Agmarknet" if (m.get("is_sample_data") or "demo" in raw_src or "sample" in raw_src) else "Admin Updated"
        m["display_source"] = display_src
        m["source_label"] = display_src

    summary = {
        "market_count": len(markets),
        "primary_unit": primary_unit,
        "highest": highest,
        "lowest": lowest,
        "modal_spread": spread,
        "has_mixed_units": has_mixed_units,
        "units_present": units,
        "has_mixed_dates": has_mixed_dates,
        "dates_present": dates,
    }

    return {
        "crop": dict(crop_row),
        "markets": markets,
        "summary": summary,
        "disclaimer_kn": TRANSPORT_DISCLAIMER_KN,
        "disclaimer_en": TRANSPORT_DISCLAIMER_EN,
    }
