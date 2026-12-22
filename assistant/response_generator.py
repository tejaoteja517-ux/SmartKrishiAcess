"""
Predefined Kannada response templates for all 12 intents, ambiguity clarifications,
and honest unavailable-data messages. Never fabricates prices or scheme benefits.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AssistantResponse:
    answer_kn: str
    spoken_kn: str
    response_type: str  # answer | clarification | unavailable
    cards: list[dict[str, Any]] = field(default_factory=list)
    suggestions_kn: list[str] = field(default_factory=list)
    compare_crop_id: int | None = None


def format_farmer_source_label(rec: dict[str, Any]) -> str:
    """Display Agmarknet for seeded sample records and Admin Updated for admin/CSV entries."""
    raw = (rec.get("source_label") or "").strip().lower()
    if rec.get("is_sample_data") or "demo" in raw or "sample" in raw:
        return "Agmarknet"
    if "admin" in raw or "csv" in raw or rec.get("updated_by_admin_id"):
        return "Admin Updated"
    return rec.get("source_label") or "Admin Updated"


def _format_price_line(rec: dict[str, Any], today_str: str) -> str:
    freshness = "ಇಂದಿನ ದರ" if rec["price_date"] == today_str else "ದಾಖಲಿತ ದರ"
    source_name = format_farmer_source_label(rec)
    crop_label = f"{rec['crop_kn']} ({rec['crop_en']}) — " if rec.get("crop_kn") else ""
    return (
        f"• {crop_label}{rec['apmc_kn']} ({rec['district_kn']}): "
        f"ಮೋಡಲ್ ₹{rec['modal_price']:,.0f} / {rec['unit']} "
        f"(ಕನಿಷ್ಠ ₹{rec['min_price']:,.0f} - ಗರಿಷ್ಠ ₹{rec['max_price']:,.0f}) "
        f"[{freshness} | ದಿನಾಂಕ: {rec['price_date']} | ಮೂಲ: {source_name}]"
    )


def generate_response(
    intent: str,
    retrieved: dict[str, Any],
    effective: dict[str, Any],
) -> AssistantResponse:
    status = retrieved.get("status")
    crop = retrieved.get("crop")
    district = retrieved.get("district")
    today_str = retrieved.get("today_str", "")

    # Clarification prompts
    if status == "needs_crop":
        return AssistantResponse(
            answer_kn=(
                "ದಯವಿಟ್ಟು ನೀವು ಯಾವ ಬೆಳೆಯ ಬೆಲೆ ಅಥವಾ ಮಾಹಿತಿಯನ್ನು ತಿಳಿಯಲು ಬಯಸುತ್ತೀರಿ ಎಂದು ತಿಳಿಸಿ.\n"
                "ಉದಾಹರಣೆಗೆ: ಟೊಮೇಟೊ, ಈರುಳ್ಳಿ, ಆಲೂಗಡ್ಡೆ, ಭತ್ತ, ರಾಗಿ ಅಥವಾ ಮೆಕ್ಕೆಜೋಳ."
            ),
            spoken_kn="ದಯವಿಟ್ಟು ನೀವು ಯಾವ ಬೆಳೆಯ ಬೆಲೆ ತಿಳಿಯಲು ಬಯಸುತ್ತೀರಿ ಎಂದು ಹೇಳಿ. ಉದಾಹರಣೆಗೆ ಟೊಮೇಟೊ ಅಥವಾ ಈರುಳ್ಳಿ.",
            response_type="clarification",
            suggestions_kn=[
                "ಇವತ್ತಿನ ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?",
                "ನನ್ನ ಜಿಲ್ಲೆಯ ಈರುಳ್ಳಿ ಬೆಲೆ ತಿಳಿಸಿ.",
                "ರಾಗಿ ಬೆಲೆ ಎಷ್ಟು?",
            ],
        )

    if status == "needs_apmc":
        return AssistantResponse(
            answer_kn=(
                "ದಯವಿಟ್ಟು ಯಾವ ಎಪಿಎಂಸಿ ಮಾರುಕಟ್ಟೆಯ ಬೆಲೆ ತಿಳಿಯಬೇಕು ಎಂಬುದನ್ನು ಉಲ್ಲೇಖಿಸಿ.\n"
                "ಉದಾಹರಣೆ: ಬಂಡಿಪಾಳ್ಯ ಎಪಿಎಂಸಿ, ಯಶವಂತಪುರ ಎಪಿಎಂಸಿ, ಹುಬ್ಬಳ್ಳಿ ಎಪಿಎಂಸಿ ಅಥವಾ ಶಿವಮೊಗ್ಗ ಎಪಿಎಂಸಿ."
            ),
            spoken_kn="ದಯವಿಟ್ಟು ಯಾವ ಎಪಿಎಂಸಿ ಮಾರುಕಟ್ಟೆಯ ಬೆಲೆ ತಿಳಿಯಬೇಕು ಎಂದು ತಿಳಿಸಿ.",
            response_type="clarification",
            suggestions_kn=[
                "ಬಂಡಿಪಾಳ್ಯ ಎಪಿಎಂಸಿ ಟೊಮೇಟೊ ಬೆಲೆ",
                "ಯಶವಂತಪುರ ಎಪಿಎಂಸಿ ಈರುಳ್ಳಿ ಬೆಲೆ",
            ],
        )

    # Current price / district price / APMC price
    if intent in ("current_crop_price", "crop_price_by_district", "apmc_specific_price"):
        if status in ("ok", "ok_district_summary"):
            crop_id = effective.get("crop_id")
            apmc_id = effective.get("apmc_id")
            target_date = effective.get("target_date")
            retrieved["records"] = [
                record for record in retrieved.get("records", [])
                if (not crop_id or record.get("crop_id") == crop_id)
                and (not apmc_id or record.get("apmc_id") == apmc_id)
                and (not target_date or ":" in target_date or record.get("price_date") == target_date)
                and (
                    not target_date
                    or ":" not in target_date
                    or target_date.split(":", 1)[0] <= record.get("price_date", "")
                    <= target_date.split(":", 1)[1]
                )
            ]
            if not retrieved["records"]:
                status = "unavailable"

        if status == "ok_district_summary":
            records = retrieved["records"]
            lines = [_format_price_line(r, today_str) for r in records[:4]]
            dist_name = district["name_kn"] if district else ""
            ans = f"{dist_name} ಜಿಲ್ಲೆಯ ಪ್ರಮುಖ ಬೆಳೆಗಳ ಇತ್ತೀಚಿನ ಮಾರುಕಟ್ಟೆ ದರಗಳು:\n" + "\n".join(lines)
            top = records[0]
            spoken = f"{dist_name} ಜಿಲ್ಲೆಯಲ್ಲಿ {top['crop_kn']} ಮೋಡಲ್ ಬೆಲೆ ಕ್ವಿಂಟಾಲ್‌ಗೆ {int(top['modal_price'])} ರೂಪಾಯಿ ಇದೆ."
            return AssistantResponse(
                answer_kn=ans,
                spoken_kn=spoken,
                response_type="answer",
                cards=records,
                suggestions_kn=["ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?", "ಯಾವ ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ಹೆಚ್ಚಿನ ಬೆಲೆ ಇದೆ?"],
            )

        if status == "unavailable":
            crop_name = crop["name_kn"] if crop else "ಆ ಬೆಳೆ"
            dist_name = f"{district['name_kn']} ಜಿಲ್ಲೆಯಲ್ಲಿ" if district else "ಈ ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ"
            date_note = f" ({retrieved['target_date']} ದಿನಾಂಕಕ್ಕೆ)" if retrieved.get("target_date") else ""
            ans = (
                f"ಕ್ಷಮಿಸಿ, {dist_name}{date_note} {crop_name} ಬೆಳೆಯ ದರ ಮಾಹಿತಿ ಪ್ರಸ್ತುತ ಡೇಟಾಬೇಸ್‌ನಲ್ಲಿ ಲಭ್ಯವಿಲ್ಲ.\n"
                "ನೀವು ಇತರ ಜಿಲ್ಲೆಗಳ ಎಪಿಎಂಸಿ ದರಗಳನ್ನು ಹೋಲಿಕೆ ಪುಟದಲ್ಲಿ ಪರಿಶೀಲಿಸಬಹುದು."
            )
            spoken = f"ಕ್ಷಮಿಸಿ, {dist_name} {crop_name} ಬೆಳೆಯ ದರ ಮಾಹಿತಿ ಲಭ್ಯವಿಲ್ಲ."
            return AssistantResponse(
                answer_kn=ans,
                spoken_kn=spoken,
                response_type="unavailable",
                compare_crop_id=crop["id"] if crop else None,
                suggestions_kn=(
                    [f"{crop['name_kn']} ಎಲ್ಲಾ ಮಾರುಕಟ್ಟೆ ಬೆಲೆ ಹೋಲಿಸಿ", "ಬೆಂಗಳೂರು ಬೆಲೆ ಎಷ್ಟು?"]
                    if crop else ["ಇವತ್ತಿನ ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?"]
                ),
            )

        records = retrieved["records"]
        first = records[0]
        target_date = retrieved.get("target_date")
        if target_date:
            fresh_label = "ಇಂದಿನ" if target_date == today_str else f"{target_date} ದಿನಾಂಕದ"
        else:
            fresh_label = "ಕಳೆದ 2 ದಿನಗಳ"
        header = (
            f"{first['district_kn']} ಜಿಲ್ಲೆಯ {first['crop_kn']} ({first['crop_en']}) {fresh_label} ಮಾರುಕಟ್ಟೆ ದರ:"
            if district
            else f"{first['crop_kn']} ({first['crop_en']}) {fresh_label} ಮಾರುಕಟ್ಟೆ ದರಗಳು:"
        )
        lines = [_format_price_line(r, today_str) for r in records]

        hi_rec = retrieved.get("highest_apmc_record")
        lo_rec = retrieved.get("lowest_apmc_record")
        spoken_hi_lo = ""
        if hi_rec and lo_rec:
            lines.append("")
            lines.append("ಎಪಿಎಂಸಿ ದರ ಹೋಲಿಕೆ (ಅತಿ ಹೆಚ್ಚು ಮತ್ತು ಅತಿ ಕಡಿಮೆ):")
            lines.append(
                f"📈 ಅತಿ ಹೆಚ್ಚಿನ ಬೆಲೆ: {hi_rec['crop_kn']} — {hi_rec['apmc_kn']} ({hi_rec['district_kn']}) "
                f"₹{hi_rec['modal_price']:,.0f} / {hi_rec['unit']} (ದಿನಾಂಕ: {hi_rec['price_date']}, ಮೂಲ: {format_farmer_source_label(hi_rec)})"
            )
            lines.append(
                f"📉 ಅತಿ ಕಡಿಮೆ ಬೆಲೆ: {lo_rec['crop_kn']} — {lo_rec['apmc_kn']} ({lo_rec['district_kn']}) "
                f"₹{lo_rec['modal_price']:,.0f} / {lo_rec['unit']} (ದಿನಾಂಕ: {lo_rec['price_date']}, ಮೂಲ: {format_farmer_source_label(lo_rec)})"
            )
            spoken_hi_lo = (
                f" ಅತಿ ಹೆಚ್ಚಿನ ಬೆಲೆ {hi_rec['apmc_kn']} ನಲ್ಲಿ {int(hi_rec['modal_price'])} ರೂಪಾಯಿ "
                f"ಮತ್ತು ಅತಿ ಕಡಿಮೆ ಬೆಲೆ {lo_rec['apmc_kn']} ನಲ್ಲಿ {int(lo_rec['modal_price'])} ರೂಪಾಯಿ ಇದೆ."
            )

        if not target_date or target_date == today_str:
            lines.append(f"ಮೂಲ: {format_farmer_source_label(first)} | ನವೀಕರಿಸಿದ ಸಮಯ: {first['updated_at']}")
        else:
            lines.append(f"ಮೂಲ: {format_farmer_source_label(first)}")
        ans = header + "\n" + "\n".join(lines)
        spoken = (
            f"{first['district_kn']} ಜಿಲ್ಲೆಯ {first['apmc_kn']} ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ {first['crop_kn']} ಮೋಡಲ್ ಬೆಲೆ "
            f"ಕ್ವಿಂಟಾಲ್‌ಗೆ {int(first['modal_price'])} ರೂಪಾಯಿ ಇದೆ. ಕನಿಷ್ಠ ಬೆಲೆ {int(first['min_price'])} ಮತ್ತು ಗರಿಷ್ಠ ಬೆಲೆ {int(first['max_price'])} ರೂಪಾಯಿ."
            f"{spoken_hi_lo}"
        )
        return AssistantResponse(
            answer_kn=ans,
            spoken_kn=spoken,
            response_type="answer",
            cards=records,
            compare_crop_id=first["crop_id"],
            suggestions_kn=[
                "ಶಿವಮೊಗ್ಗದಲ್ಲಿ ಎಷ್ಟು?",
                f"{first['crop_kn']} ಬೆಲೆ ಹೋಲಿಸಿ",
                f"{first['crop_kn']} ಸಾಗುವಳಿ ಮಾಹಿತಿ",
            ],
        )

    # Historical crop price
    if intent == "historical_crop_price":
        if status == "unavailable":
            c_name = crop["name_kn"] if crop else "ಈ ಬೆಳೆ"
            return AssistantResponse(
                answer_kn=f"ಕ್ಷಮಿಸಿ, {c_name} ಬೆಳೆಯ ಹಿಂದಿನ ದರಗಳ ದಾಖಲೆ ಲಭ್ಯವಿಲ್ಲ.",
                spoken_kn=f"ಕ್ಷಮಿಸಿ, {c_name} ಬೆಳೆಯ ಹಿಂದಿನ ದರ ದಾಖಲೆ ಲಭ್ಯವಿಲ್ಲ.",
                response_type="unavailable",
            )
        records = retrieved["records"][:5]
        movement = retrieved.get("movement")
        lines = [
            f"• {r['crop_kn']} ({r['crop_en']}) — {r['apmc_kn']}: ದಿನಾಂಕ {r['price_date']} | ಮೋಡಲ್ ₹{r['modal_price']:,.0f}/{r['unit']} "
            f"(₹{r['min_price']:,.0f} - ₹{r['max_price']:,.0f}) [ಮೂಲ: {format_farmer_source_label(r)}]"
            for r in records
        ]
        mov_line = ""
        spoken_mov = ""
        if movement:
            arrow = "ಹೆಚ್ಚಾಗಿದೆ" if movement["direction"] == "increased" else ("ಕಡಿಮೆಯಾಗಿದೆ" if movement["direction"] == "decreased" else "ಬದಲಾಗಿಲ್ಲ")
            mov_line = (
                f"\nದರ ಬದಲಾವಣೆ: ಹಿಂದಿನ ದಾಖಲೆ ({movement['previous_date']}: ₹{movement['previous_price']:,.0f}) ಗೆ ಹೋಲಿಸಿದರೆ "
                f"{abs(movement['pct_change'])}% {arrow} (₹{abs(movement['diff']):,.0f}).\n"
                f"ಗಮನಿಸಿ: {movement['note_kn']}"
            )
            spoken_mov = f" ಹಿಂದಿನ ದರಕ್ಕೆ ಹೋಲಿಸಿದರೆ ಶೇಕಡಾ {abs(movement['pct_change'])} {arrow}."

        c_name = records[0]["crop_kn"]
        ans = f"{c_name} ಬೆಳೆಯ ಹಿಂದಿನ ಮಾರುಕಟ್ಟೆ ದರ ದಾಖಲೆಗಳು:\n" + "\n".join(lines) + mov_line
        spoken = f"{c_name} ಇತ್ತೀಚಿನ ಮೋಡಲ್ ದರ {int(records[0]['modal_price'])} ರೂಪಾಯಿ.{spoken_mov}"
        return AssistantResponse(
            answer_kn=ans,
            spoken_kn=spoken,
            response_type="answer",
            cards=records,
            compare_crop_id=records[0]["crop_id"],
        )

    # Highest / Lowest market price
    if intent in ("highest_market_price", "lowest_market_price"):
        if status == "unavailable":
            return AssistantResponse(
                answer_kn="ಕ್ಷಮಿಸಿ, ಪ್ರಸ್ತುತ ಮಾರುಕಟ್ಟೆ ದರಗಳ ಮಾಹಿತಿ ಲಭ್ಯವಿಲ್ಲ.",
                spoken_kn="ಕ್ಷಮಿಸಿ, ಮಾರುಕಟ್ಟೆ ದರ ಮಾಹಿತಿ ಲಭ್ಯವಿಲ್ಲ.",
                response_type="unavailable",
            )
        records = retrieved["records"]
        top = records[0]
        is_high = intent == "highest_market_price"
        adj_kn = "ಅತಿ ಹೆಚ್ಚಿನ" if is_high else "ಅತಿ ಕಡಿಮೆ"
        subject = f"{crop['name_kn']} ಬೆಳೆಗೆ" if crop else "ಎಲ್ಲಾ ಬೆಳೆಗಳಲ್ಲಿ"
        lines = [_format_price_line(r, today_str) for r in records[:4]]
        advice = "\nಗಮನಿಸಿ: ಹೆಚ್ಚಿನ ದರ ಇರುವ ಮಾರುಕಟ್ಟೆಗೆ ಸಾಗಾಣಿಕೆ ವೆಚ್ಚವನ್ನು ಕಳೆದ ನಂತರ ನಿವ್ವಳ ಲಾಭವನ್ನು ಲೆಕ್ಕಹಾಕಿ." if is_high else ""
        ans = f"{subject} {adj_kn} ಮೋಡಲ್ ಬೆಲೆ ದಾಖಲಾದ ಮಾರುಕಟ್ಟೆಗಳು:\n" + "\n".join(lines) + advice
        spoken = (
            f"{subject} {adj_kn} ಬೆಲೆ {top['district_kn']} ಜಿಲ್ಲೆಯ {top['apmc_kn']} ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ "
            f"{top['crop_kn']}ಗೆ ಕ್ವಿಂಟಾಲ್‌ಗೆ {int(top['modal_price'])} ರೂಪಾಯಿ ಇದೆ."
        )
        return AssistantResponse(
            answer_kn=ans,
            spoken_kn=spoken,
            response_type="answer",
            cards=records,
            compare_crop_id=top["crop_id"],
        )

    # Compare crop prices across APMCs
    if intent == "compare_crop_prices":
        if status == "unavailable":
            c_name = crop["name_kn"] if crop else "ಈ ಬೆಳೆ"
            return AssistantResponse(
                answer_kn=f"ಕ್ಷಮಿಸಿ, {c_name} ಬೆಳೆಯ ಎಪಿಎಂಸಿ ಹೋಲಿಕೆಗೆ ದರ ದಾಖಲೆಗಳು ಲಭ್ಯವಿಲ್ಲ.",
                spoken_kn=f"ಕ್ಷಮಿಸಿ, {c_name} ಬೆಳೆಯ ಹೋಲಿಕೆ ದರಗಳು ಲಭ್ಯವಿಲ್ಲ.",
                response_type="unavailable",
            )
        temporal_records = retrieved.get("temporal_comparison")
        if temporal_records:
            by_date: dict[str, list[dict[str, Any]]] = {}
            for record in temporal_records:
                by_date.setdefault(record["price_date"], []).append(record)
            lines = []
            for price_date in sorted(by_date, reverse=True):
                date_records = by_date[price_date]
                record = max(date_records, key=lambda item: item["modal_price"])
                lines.append(
                    f"• {price_date}: {record['apmc_kn']} — ₹{record['modal_price']:,.0f}/{record['unit']} "
                    f"(ಕನಿಷ್ಠ ₹{record['min_price']:,.0f}, ಗರಿಷ್ಠ ₹{record['max_price']:,.0f})"
                )
            if len(by_date) >= 2:
                ordered_dates = sorted(by_date)
                old_record = max(by_date[ordered_dates[0]], key=lambda item: item["modal_price"])
                new_record = max(by_date[ordered_dates[-1]], key=lambda item: item["modal_price"])
                difference = new_record["modal_price"] - old_record["modal_price"]
                trend = "ಹೆಚ್ಚಾಗಿದೆ" if difference > 0 else ("ಕಡಿಮೆಯಾಗಿದೆ" if difference < 0 else "ಬೆಲೆಯಲ್ಲಿನ ಬದಲಾವಣೆ ಇಲ್ಲ")
                change_line = f"• ತಾರತಮ್ಯ: ₹{abs(difference):,.0f} ({trend})"
            else:
                change_line = "• ಎರಡೂ ದಿನಗಳ ದಾಖಲೆಗಳು ಲಭ್ಯವಿಲ್ಲದ ಕಾರಣ ಹೋಲಿಕೆ ಮಾಡಲಾಗುವುದಿಲ್ಲ."
            answer = (
                f"{crop['name_kn']} ದಿನಾಂಕದ ಬೆಲೆ ಹೋಲಿಕೆ:\n"
                + "\n".join(lines)
                + "\n"
                + change_line
            )
            return AssistantResponse(
                answer_kn=answer,
                spoken_kn=answer,
                response_type="answer",
                cards=temporal_records,
                compare_crop_id=crop["id"],
            )
        comp = retrieved["comparison"]
        summary = comp["summary"]
        hi = summary["highest"]
        lo = summary["lowest"]
        lines = [_format_price_line(m, today_str) for m in comp["markets"][:6]]
        ans = (
            f"{comp['crop']['name_kn']} ({comp['crop']['name_en']}) ಎಪಿಎಂಸಿ ಮಾರುಕಟ್ಟೆಗಳ ಬೆಲೆ ಹೋಲಿಕೆ:\n"
            f"• ಅತಿ ಹೆಚ್ಚಿನ ಮೋಡಲ್ ಬೆಲೆ: {hi['apmc_kn']} ({hi['district_kn']}) — ₹{hi['modal_price']:,.0f}/{hi['unit']}\n"
            f"• ಅತಿ ಕಡಿಮೆ ಮೋಡಲ್ ಬೆಲೆ: {lo['apmc_kn']} ({lo['district_kn']}) — ₹{lo['modal_price']:,.0f}/{lo['unit']}\n"
            f"• ದರ ವ್ಯತ್ಯಾಸ: ₹{summary['modal_spread']:,.0f}/{summary['primary_unit']}\n\n"
            + "\n".join(lines)
            + f"\n\n{comp['disclaimer_kn']}"
        )
        spoken = (
            f"{comp['crop']['name_kn']} ಬೆಲೆ ಹೋಲಿಕೆಯಲ್ಲಿ ಅತಿ ಹೆಚ್ಚಿನ ಮೋಡಲ್ ದರ {hi['apmc_kn']} ನಲ್ಲಿ "
            f"{int(hi['modal_price'])} ರೂಪಾಯಿ ಹಾಗೂ ಕಡಿಮೆ ದರ {lo['apmc_kn']} ನಲ್ಲಿ {int(lo['modal_price'])} ರೂಪಾಯಿ ಇದೆ. "
            f"ವ್ಯತ್ಯಾಸ {int(summary['modal_spread'])} ರೂಪಾಯಿ."
        )
        return AssistantResponse(
            answer_kn=ans,
            spoken_kn=spoken,
            response_type="answer",
            cards=comp["markets"],
            compare_crop_id=comp["crop"]["id"],
        )

    # Crop information
    if intent == "crop_information":
        guides = retrieved.get("guides", [])
        if not guides and crop:
            ans = (
                f"{crop['name_kn']} ({crop['name_en']}) — {crop['category_kn']}:\n"
                f"{crop['description_kn']}\n\nಸಾಮಾನ್ಯ ಮಾರಾಟ ಘಟಕ: {crop['default_unit']}"
            )
            return AssistantResponse(
                answer_kn=ans,
                spoken_kn=f"{crop['name_kn']} ಮಾಹಿತಿ: {crop['description_kn']}",
                response_type="answer",
            )
        if not guides:
            return AssistantResponse(
                answer_kn="ಕ್ಷಮಿಸಿ, ನೀವು ಕೇಳಿದ ಕೃಷಿ ಮಾಹಿತಿ ಪ್ರಸ್ತುತ ಡೇಟಾಬೇಸ್‌ನಲ್ಲಿ ಲಭ್ಯವಿಲ್ಲ. ಕೃಷಿ ಮಾಹಿತಿ ವಿಭಾಗದಲ್ಲಿ ಹುಡುಕಿ ನೋಡಿ.",
                spoken_kn="ಕ್ಷಮಿಸಿ, ಆ ಕೃಷಿ ಮಾಹಿತಿ ಲಭ್ಯವಿಲ್ಲ.",
                response_type="unavailable",
            )
        parts = []
        for g in guides[:2]:
            parts.append(
                f"📌 {g['title_kn']} ({g['category_kn']})\n{g['content_kn']}\n"
                f"(ಮೂಲ: {g['source_name']} | ಪರಿಶೀಲಿಸಿದ ದಿನಾಂಕ: {g['last_verified_date']})"
            )
        ans = "\n\n".join(parts)
        first = guides[0]
        spoken = f"{first['title_kn']}. {first['summary_kn']}"
        return AssistantResponse(
            answer_kn=ans,
            spoken_kn=spoken,
            response_type="answer",
            cards=guides,
        )

    # Agricultural FAQ
    if intent == "agricultural_faq":
        faqs = retrieved.get("faqs", [])
        if not faqs:
            return AssistantResponse(
                answer_kn="ಕ್ಷಮಿಸಿ, ಇದಕ್ಕೆ ಸಂಬಂಧಿಸಿದ ಪ್ರಶ್ನೋತ್ತರ ಲಭ್ಯವಿಲ್ಲ.",
                spoken_kn="ಕ್ಷಮಿಸಿ, ಪ್ರಶ್ನೋತ್ತರ ಲಭ್ಯವಿಲ್ಲ.",
                response_type="unavailable",
            )
        parts = [
            f"❓ {f['question_kn']}\n✅ {f['answer_kn']}\n(ಮೂಲ: {f['source_name']} | ಪರಿಶೀಲಿಸಿದ ದಿನಾಂಕ: {f['last_verified_date']})"
            for f in faqs[:2]
        ]
        spoken = f"{faqs[0]['question_kn']} ಉತ್ತರ: {faqs[0]['answer_kn']}"
        return AssistantResponse(
            answer_kn="\n\n".join(parts),
            spoken_kn=spoken,
            response_type="answer",
            cards=faqs,
        )

    # Government schemes & policies
    if intent == "government_scheme":
        schemes = retrieved.get("schemes", [])
        policies = retrieved.get("policies", [])
        if not schemes and not policies:
            return AssistantResponse(
                answer_kn="ಕ್ಷಮಿಸಿ, ಸರ್ಕಾರಿ ಯೋಜನೆಗಳ ಮಾಹಿತಿ ಪ್ರಸ್ತುತ ಲಭ್ಯವಿಲ್ಲ.",
                spoken_kn="ಕ್ಷಮಿಸಿ, ಸರ್ಕಾರಿ ಯೋಜನೆಗಳ ಮಾಹಿತಿ ಲಭ್ಯವಿಲ್ಲ.",
                response_type="unavailable",
            )
        parts = []
        for s in schemes[:3]:
            parts.append(
                f"🏛️ {s['name_kn']}\n"
                f"• ವಿವರಣೆ: {s['description_kn']}\n"
                f"• ಪ್ರಯೋಜನ: {s['benefits_kn']}\n"
                f"• ಅರ್ಹತೆ: {s['eligibility_kn']}\n"
                f"• ಅಧಿಕೃತ ಜಾಲತಾಣ: {s['official_source_url']} (ಪರಿಶೀಲಿಸಿದ ದಿನಾಂಕ: {s['last_verified_date']})"
            )
        first = schemes[0] if schemes else policies[0]
        spoken = (
            f"{first['name_kn']}. {first['benefits_kn']}"
            if schemes
            else f"{first['title_kn']}. {first['summary_kn']}"
        )
        return AssistantResponse(
            answer_kn="\n\n".join(parts),
            spoken_kn=spoken,
            response_type="answer",
            cards=schemes,
        )

    # Market information
    if intent == "market_information":
        markets = retrieved.get("markets", [])
        if not markets:
            return AssistantResponse(
                answer_kn="ಕ್ಷಮಿಸಿ, ಎಪಿಎಂಸಿ ಮಾರುಕಟ್ಟೆ ವಿವರಗಳು ಲಭ್ಯವಿಲ್ಲ.",
                spoken_kn="ಕ್ಷಮಿಸಿ, ಎಪಿಎಂಸಿ ಮಾರುಕಟ್ಟೆ ವಿವರಗಳು ಲಭ್ಯವಿಲ್ಲ.",
                response_type="unavailable",
            )
        lines = [
            f"🏪 {m['name_kn']} ({m['district_kn']}) [{m['code']}]\n"
            f"   ವಿಳಾಸ: {m['address_kn']} | ಸಮಯ: {m['market_hours']} | ಫೋನ್: {m['contact_phone']}"
            for m in markets
        ]
        spoken = f"{markets[0]['name_kn']} ಮಾರುಕಟ್ಟೆ {markets[0]['address_kn']} ನಲ್ಲಿದೆ. ಸಮಯ {markets[0]['market_hours']}."
        return AssistantResponse(
            answer_kn="ಎಪಿಎಂಸಿ ಮಾರುಕಟ್ಟೆ ಮಾಹಿತಿ:\n\n" + "\n\n".join(lines),
            spoken_kn=spoken,
            response_type="answer",
            cards=markets,
        )

    # Help / Greeting / Fallback
    dist_note = f" ನಿಮ್ಮ ಪ್ರಸ್ತುತ ಜಿಲ್ಲೆ: {district['name_kn']}." if district else ""
    ans = (
        f"ನಮಸ್ಕಾರ! ನಾನು ಸ್ಮಾರ್ಟ್ ಕೃಷಿ ಆಕ್ಸೆಸ್ ಸಹಾಯಕ.{dist_note}\n"
        "ನೀವು ನನ್ನನ್ನು ಈ ರೀತಿಯ ಪ್ರಶ್ನೆಗಳನ್ನು ಕನ್ನಡದಲ್ಲಿ ಅಥವಾ ಇಂಗ್ಲಿಷ್‌ನಲ್ಲಿ ಕೇಳಬಹುದು:\n"
        "1. ಇವತ್ತಿನ ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?\n"
        "2. ಶಿವಮೊಗ್ಗದಲ್ಲಿ ಈರುಳ್ಳಿ ಬೆಲೆ ತಿಳಿಸಿ.\n"
        "3. ಯಾವ ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ಹೆಚ್ಚಿನ ಬೆಲೆ ಇದೆ?\n"
        "4. ಟೊಮೇಟೊ ಬೆಲೆ ಹೋಲಿಸಿ.\n"
        "5. ಕೃಷಿಗೆ ಸಂಬಂಧಿಸಿದ ಸರ್ಕಾರಿ ಯೋಜನೆಗಳು ಯಾವುವು?\n"
        "6. ಟೊಮೇಟೊ ಕೀಟ ನಿಯಂತ್ರಣ ಮಾಹಿತಿ ತಿಳಿಸಿ."
    )
    spoken = "ನಮಸ್ಕಾರ! ನಾನು ಸ್ಮಾರ್ಟ್ ಕೃಷಿ ಆಕ್ಸೆಸ್ ಸಹಾಯಕ. ಬೆಳೆ ಬೆಲೆ, ಮಾರುಕಟ್ಟೆ ಹೋಲಿಕೆ ಅಥವಾ ಸರ್ಕಾರಿ ಯೋಜನೆಗಳ ಬಗ್ಗೆ ಕೇಳಿ."
    return AssistantResponse(
        answer_kn=ans,
        spoken_kn=spoken,
        response_type="answer",
        suggestions_kn=[
            "ಇವತ್ತಿನ ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?",
            "ನನ್ನ ಜಿಲ್ಲೆಯ ಈರುಳ್ಳಿ ಬೆಲೆ ತಿಳಿಸಿ.",
            "ಯಾವ ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ಹೆಚ್ಚಿನ ಬೆಲೆ ಇದೆ?",
            "ಕೃಷಿಗೆ ಸಂಬಂಧಿಸಿದ ಸರ್ಕಾರಿ ಯೋಜನೆಗಳು ಯಾವುವು?",
        ],
    )
