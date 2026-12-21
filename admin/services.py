"""Admin authentication, CRUD, CSV import, statistics, and audit services."""

from __future__ import annotations

import csv
import hmac
import io
import re
from typing import Any, Optional

from config import settings
from database.db import bump_cache_version, get_db
from database.seed_data import hash_password, verify_password
from services.price_service import upsert_crop_price


def register_admin(
    full_name: str,
    mobile: str,
    district_id: int,
    username: str,
    password: str,
    secret_key: str,
) -> dict[str, Any]:
    """Register a new APMC admin after verifying ADMIN_REGISTRATION_SECRET from .env."""
    expected_secret = settings.get_admin_registration_secret()
    if not expected_secret:
        raise ValueError("ADMIN_REGISTRATION_SECRET is not configured in .env file.")
    if not secret_key or not hmac.compare_digest(secret_key.strip(), expected_secret):
        raise ValueError("Invalid secret key. Please check ADMIN_REGISTRATION_SECRET in .env.")

    clean_name = " ".join(full_name.strip().split())
    if len(clean_name) < 2:
        raise ValueError("Name must be at least 2 characters.")

    digits = re.sub(r"\D", "", mobile)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValueError("Please enter a valid 10-digit mobile number.")

    clean_user = username.strip()
    if len(clean_user) < 3:
        raise ValueError("Username must be at least 3 characters.")
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters.")

    with get_db() as conn:
        dist = conn.execute("SELECT id FROM districts WHERE id = ?", (district_id,)).fetchone()
        if not dist:
            raise ValueError("Selected APMC district is invalid.")

        existing = conn.execute(
            "SELECT id FROM admin_users WHERE username = ?", (clean_user,)
        ).fetchone()
        if existing:
            raise ValueError("Username already exists. Please choose another.")

        cur = conn.execute(
            """
            INSERT INTO admin_users (username, full_name, mobile, district_id, password_hash, role, is_active, last_login_at)
            VALUES (?, ?, ?, ?, ?, 'admin', 1, datetime('now', 'localtime'))
            """,
            (clean_user, clean_name, digits, district_id, hash_password(password)),
        )
        admin_id = int(cur.lastrowid)

    return {
        "id": admin_id,
        "username": clean_user,
        "full_name": clean_name,
        "mobile": digits,
        "district_id": district_id,
        "role": "admin",
    }


def authenticate_admin(username: str, password: str) -> Optional[dict[str, Any]]:
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM admin_users WHERE username = ? AND is_active = 1",
            (username.strip(),),
        ).fetchone()
        if not row:
            return None
        if not verify_password(password, row["password_hash"]):
            return None
        conn.execute(
            "UPDATE admin_users SET last_login_at = datetime('now', 'localtime') WHERE id = ?",
            (row["id"],),
        )
    return {
        "id": row["id"],
        "username": row["username"],
        "full_name": row["full_name"],
        "role": row["role"],
    }


def get_admin_dashboard_stats() -> dict[str, Any]:
    with get_db() as conn:
        counts = {
            "crops": conn.execute("SELECT COUNT(*) FROM crops").fetchone()[0],
            "aliases": conn.execute("SELECT COUNT(*) FROM crop_aliases").fetchone()[0],
            "districts": conn.execute("SELECT COUNT(*) FROM districts").fetchone()[0],
            "apmcs": conn.execute("SELECT COUNT(*) FROM apmc_markets").fetchone()[0],
            "prices": conn.execute("SELECT COUNT(*) FROM daily_crop_prices").fetchone()[0],
            "farmers": conn.execute("SELECT COUNT(*) FROM farmers").fetchone()[0],
            "schemes": conn.execute("SELECT COUNT(*) FROM government_schemes").fetchone()[0],
            "faqs": conn.execute("SELECT COUNT(*) FROM agricultural_faqs").fetchone()[0],
            "agri_info": conn.execute("SELECT COUNT(*) FROM agricultural_info").fetchone()[0],
            "queries": conn.execute("SELECT COUNT(*) FROM assistant_conversations").fetchone()[0],
            "alerts": conn.execute("SELECT COUNT(*) FROM price_alerts WHERE is_active = 1").fetchone()[0],
        }
        avg_lat = conn.execute(
            "SELECT COALESCE(AVG(latency_ms), 0) FROM assistant_conversations"
        ).fetchone()[0]
        counts["avg_latency_ms"] = round(float(avg_lat), 2)

        intent_stats = conn.execute(
            """
            SELECT detected_intent, COUNT(*) AS cnt, ROUND(AVG(latency_ms), 2) AS avg_ms
            FROM assistant_conversations
            GROUP BY detected_intent
            ORDER BY cnt DESC
            """
        ).fetchall()

        recent_queries = conn.execute(
            """
            SELECT ac.*, f.name AS farmer_name
            FROM assistant_conversations ac
            LEFT JOIN farmers f ON f.id = ac.farmer_id
            ORDER BY ac.id DESC
            LIMIT 12
            """
        ).fetchall()

        farmer_district_summary = conn.execute(
            """
            SELECT d.name_en, d.name_kn, COUNT(f.id) AS farmer_count
            FROM districts d
            LEFT JOIN farmers f ON f.district_id = d.id
            GROUP BY d.id
            ORDER BY farmer_count DESC, d.name_en ASC
            """
        ).fetchall()

    return {
        "counts": counts,
        "intent_stats": [dict(r) for r in intent_stats],
        "recent_queries": [dict(r) for r in recent_queries],
        "farmer_district_summary": [dict(r) for r in farmer_district_summary],
    }


def list_prices_paginated(
    search: str = "",
    district_id: Optional[int] = None,
    crop_id: Optional[int] = None,
    sort_by: str = "price_date",
    sort_dir: str = "desc",
    page: int = 1,
    page_size: int = 15,
) -> dict[str, Any]:
    allowed_sort = {
        "price_date": "p.price_date",
        "modal_price": "p.modal_price",
        "crop": "c.name_en",
        "district": "d.name_en",
        "updated_at": "p.updated_at",
    }
    order_col = allowed_sort.get(sort_by, "p.price_date")
    order_dir = "ASC" if sort_dir.lower() == "asc" else "DESC"

    clauses = ["1=1"]
    params: list[Any] = []
    if district_id:
        clauses.append("p.district_id = ?")
        params.append(district_id)
    if crop_id:
        clauses.append("p.crop_id = ?")
        params.append(crop_id)
    if search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(c.name_en LIKE ? OR c.name_kn LIKE ? OR a.name_en LIKE ? OR d.name_en LIKE ?)")
        params.extend([like, like, like, like])

    where_sql = " AND ".join(clauses)
    offset = max(0, (page - 1) * page_size)

    with get_db() as conn:
        total = conn.execute(
            f"""
            SELECT COUNT(*)
            FROM daily_crop_prices p
            JOIN crops c ON c.id = p.crop_id
            JOIN apmc_markets a ON a.id = p.apmc_id
            JOIN districts d ON d.id = p.district_id
            WHERE {where_sql}
            """,
            tuple(params),
        ).fetchone()[0]

        rows = conn.execute(
            f"""
            SELECT p.*, c.name_en AS crop_en, c.name_kn AS crop_kn,
                   a.name_en AS apmc_en, a.name_kn AS apmc_kn,
                   d.name_en AS district_en, d.name_kn AS district_kn
            FROM daily_crop_prices p
            JOIN crops c ON c.id = p.crop_id
            JOIN apmc_markets a ON a.id = p.apmc_id
            JOIN districts d ON d.id = p.district_id
            WHERE {where_sql}
            ORDER BY {order_col} {order_dir}, p.updated_at DESC
            LIMIT ? OFFSET ?
            """,
            (*params, page_size, offset),
        ).fetchall()

    total_pages = max(1, (int(total) + page_size - 1) // page_size)
    return {
        "items": [dict(r) for r in rows],
        "total": int(total),
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
    }


def list_price_history(limit: int = 50) -> list[dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT h.*, c.name_en AS crop_en, c.name_kn AS crop_kn,
                   a.name_en AS apmc_en, d.name_en AS district_en,
                   u.username AS admin_username
            FROM price_update_history h
            JOIN crops c ON c.id = h.crop_id
            JOIN apmc_markets a ON a.id = h.apmc_id
            JOIN districts d ON d.id = h.district_id
            LEFT JOIN admin_users u ON u.id = h.changed_by_admin_id
            ORDER BY h.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def create_district(name_en: str, name_kn: str, code: str, region: str) -> int:
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO districts (name_en, name_kn, code, region) VALUES (?, ?, ?, ?)",
            (name_en.strip(), name_kn.strip(), code.strip().upper(), region.strip()),
        )
        new_id = cur.lastrowid
    bump_cache_version()
    return int(new_id)


def create_apmc(
    district_id: int,
    name_en: str,
    name_kn: str,
    code: str,
    address_kn: str = "",
    contact_phone: str = "",
    market_hours: str = "06:00 AM - 02:00 PM",
) -> int:
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO apmc_markets (district_id, name_en, name_kn, code, address_kn, contact_phone, market_hours)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (district_id, name_en.strip(), name_kn.strip(), code.strip().upper(), address_kn.strip(), contact_phone.strip(), market_hours.strip()),
        )
        new_id = cur.lastrowid
    bump_cache_version()
    return int(new_id)


def create_crop(
    name_en: str,
    name_kn: str,
    category_en: str,
    category_kn: str,
    default_unit: str,
    image_path: str,
    description_kn: str,
    description_en: str,
    is_popular: bool,
) -> int:
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO crops
                (name_en, name_kn, category_en, category_kn, default_unit, image_path, description_kn, description_en, is_popular)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name_en.strip(), name_kn.strip(), category_en.strip(), category_kn.strip(),
                default_unit.strip(), image_path.strip() or "/static/images/crops/default_crop.svg",
                description_kn.strip(), description_en.strip(), 1 if is_popular else 0,
            ),
        )
        crop_id = int(cur.lastrowid)
        # Auto-add English and Kannada canonical names as aliases
        for alias, lang in ((name_en.strip().lower(), "en"), (name_kn.strip(), "kn")):
            conn.execute(
                "INSERT OR IGNORE INTO crop_aliases (crop_id, alias, language, alias_type) VALUES (?, ?, ?, 'canonical')",
                (crop_id, alias, lang),
            )
    bump_cache_version()
    return crop_id


def update_crop(
    crop_id: int,
    name_kn: str,
    category_kn: str,
    default_unit: str,
    description_kn: str,
    description_en: str,
    is_popular: bool,
) -> bool:
    with get_db() as conn:
        cur = conn.execute(
            """
            UPDATE crops
            SET name_kn = ?, category_kn = ?, default_unit = ?,
                description_kn = ?, description_en = ?, is_popular = ?
            WHERE id = ?
            """,
            (name_kn.strip(), category_kn.strip(), default_unit.strip(), description_kn.strip(), description_en.strip(), 1 if is_popular else 0, crop_id),
        )
    bump_cache_version()
    return cur.rowcount > 0


def list_crop_aliases(crop_id: Optional[int] = None) -> list[dict[str, Any]]:
    with get_db() as conn:
        if crop_id:
            rows = conn.execute(
                """
                SELECT ca.*, c.name_en AS crop_en, c.name_kn AS crop_kn
                FROM crop_aliases ca JOIN crops c ON c.id = ca.crop_id
                WHERE ca.crop_id = ?
                ORDER BY ca.alias ASC
                """,
                (crop_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT ca.*, c.name_en AS crop_en, c.name_kn AS crop_kn
                FROM crop_aliases ca JOIN crops c ON c.id = ca.crop_id
                ORDER BY c.name_en ASC, ca.alias ASC
                """
            ).fetchall()
    return [dict(r) for r in rows]


def add_crop_alias(crop_id: int, alias: str, language: str = "kn", alias_type: str = "synonym") -> int:
    clean_alias = alias.strip().lower() if language == "en" else alias.strip()
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO crop_aliases (crop_id, alias, language, alias_type)
            VALUES (?, ?, ?, ?)
            """,
            (crop_id, clean_alias, language, alias_type),
        )
        new_id = cur.lastrowid
    bump_cache_version()
    return int(new_id)


def delete_crop_alias(alias_id: int) -> bool:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM crop_aliases WHERE id = ?", (alias_id,))
    bump_cache_version()
    return cur.rowcount > 0


def create_faq(
    crop_id: Optional[int],
    category: str,
    question_kn: str,
    question_en: str,
    answer_kn: str,
    keywords: str,
    last_verified_date: str,
    source_name: str,
) -> int:
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO agricultural_faqs
                (crop_id, category, question_kn, question_en, answer_kn, keywords, last_verified_date, source_name)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (crop_id, category.strip(), question_kn.strip(), question_en.strip(), answer_kn.strip(), keywords.strip(), last_verified_date, source_name.strip()),
        )
        new_id = cur.lastrowid
    bump_cache_version()
    return int(new_id)


def delete_faq(faq_id: int) -> bool:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM agricultural_faqs WHERE id = ?", (faq_id,))
    bump_cache_version()
    return cur.rowcount > 0


def create_agri_info(
    crop_id: Optional[int],
    category: str,
    category_kn: str,
    title_kn: str,
    title_en: str,
    summary_kn: str,
    content_kn: str,
    keywords: str,
    season_kn: str,
    last_verified_date: str,
    source_name: str,
) -> int:
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO agricultural_info
                (crop_id, category, category_kn, title_kn, title_en, summary_kn, content_kn, keywords, season_kn, last_verified_date, source_name)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (crop_id, category.strip(), category_kn.strip(), title_kn.strip(), title_en.strip(), summary_kn.strip(), content_kn.strip(), keywords.strip(), season_kn.strip(), last_verified_date, source_name.strip()),
        )
        new_id = cur.lastrowid
    bump_cache_version()
    return int(new_id)


def delete_agri_info(info_id: int) -> bool:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM agricultural_info WHERE id = ?", (info_id,))
    bump_cache_version()
    return cur.rowcount > 0


def create_scheme(
    name_kn: str,
    name_en: str,
    category: str,
    description_kn: str,
    eligibility_kn: str,
    benefits_kn: str,
    required_documents_kn: str,
    application_procedure_kn: str,
    official_source_url: str,
    last_verified_date: str,
) -> int:
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO government_schemes
                (name_kn, name_en, category, description_kn, eligibility_kn, benefits_kn, required_documents_kn, application_procedure_kn, official_source_url, last_verified_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (name_kn.strip(), name_en.strip(), category.strip(), description_kn.strip(), eligibility_kn.strip(), benefits_kn.strip(), required_documents_kn.strip(), application_procedure_kn.strip(), official_source_url.strip(), last_verified_date),
        )
        new_id = cur.lastrowid
    bump_cache_version()
    return int(new_id)


def delete_scheme(scheme_id: int) -> bool:
    with get_db() as conn:
        cur = conn.execute("DELETE FROM government_schemes WHERE id = ?", (scheme_id,))
    bump_cache_version()
    return cur.rowcount > 0


def import_prices_from_csv(csv_text: str, admin_id: int) -> dict[str, Any]:
    """
    Import daily crop prices from validated CSV text.
    Column names are normalized and common aliases are accepted.
    """
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    if not reader.fieldnames:
        raise ValueError("CSV file has no header row.")

    header_aliases = {
        "crop": {"crop", "crop_name", "cropname", "commodity", "commodity_name", "ಬೆಳೆ"},
        "apmc": {"apmc", "apmc_code", "apmccode", "market", "market_name", "mandi", "ಮಾರುಕಟ್ಟೆ"},
        "district": {"district", "district_name", "districtname", "zilla", "ಜಿಲ್ಲೆ"},
        "min": {"min_price", "minimum_price", "min", "minimum", "lowest_price", "ಕಡಿಮೆ_ಬೆಲೆ"},
        "max": {"max_price", "maximum_price", "max", "maximum", "highest_price", "ಹೆಚ್ಚಿನ_ಬೆಲೆ"},
        "modal": {"modal_price", "modal", "modalvalue", "mode", "ಮೋಡಲ್_ಬೆಲೆ"},
        "date": {"price_date", "date", "pricedate", "arrival_date", "ದಿನಾಂಕ"},
        "unit": {"unit", "units", "ಪ್ರಮಾಣ"},
        "source": {"source_label", "source", "source_name", "ಮೂಲ"},
    }

    def canonical_header(value: str) -> str:
        normalized = re.sub(r"[^\w]+", "_", value.strip().lower(), flags=re.UNICODE).strip("_")
        for canonical, aliases in header_aliases.items():
            if normalized in aliases or normalized.replace("_", "") in {a.replace("_", "") for a in aliases}:
                return canonical
        return normalized

    canonical_fields = {canonical_header(name): name for name in reader.fieldnames if name}
    required = {"crop", "apmc", "min", "max", "modal", "date"}
    missing = required - set(canonical_fields)
    if missing:
        raise ValueError(
            "CSV must include crop, APMC, min_price, max_price, modal_price, and price_date columns"
        )

    with get_db() as conn:
        crops_lookup = {
            r["name_en"].lower(): r["id"]
            for r in conn.execute("SELECT id, name_en FROM crops").fetchall()
        }
        crops_lookup.update({
            r["name_kn"].lower(): r["id"]
            for r in conn.execute("SELECT id, name_kn FROM crops").fetchall()
        })
        for r in conn.execute("SELECT crop_id, alias FROM crop_aliases").fetchall():
            crops_lookup.setdefault(r["alias"].lower(), r["crop_id"])
        apmc_lookup: dict[str, int] = {}
        apmc_district: dict[int, int] = {}
        for r in conn.execute(
            "SELECT id, district_id, code, name_en, name_kn FROM apmc_markets"
        ).fetchall():
            apmc_district[r["id"]] = r["district_id"]
            for key in (r["code"], r["name_en"], r["name_kn"]):
                apmc_lookup[key.lower()] = r["id"]
        district_lookup = {
            r[key].lower(): r["id"]
            for r in conn.execute("SELECT id, name_en, name_kn, code FROM districts").fetchall()
            for key in ("name_en", "name_kn", "code")
        }

    imported = 0
    errors: list[str] = []
    alerts_triggered = 0

    for row_num, raw_row in enumerate(reader, start=2):
        row = {}
        for original_header, value in raw_row.items():
            if original_header:
                row[canonical_header(original_header)] = (value or "").strip()
        crop_id = crops_lookup.get(row.get("crop", "").lower())
        apmc_id = apmc_lookup.get(row.get("apmc", "").lower())
        if not crop_id:
            errors.append(f"Row {row_num}: Unknown crop '{row.get('crop', '')}'")
            continue
        if not apmc_id:
            apmc_value = row.get("apmc", "").lower()
            apmc_matches = [
                apmc_id
                for key, apmc_id in apmc_lookup.items()
                if apmc_value and (apmc_value in key or key in apmc_value)
            ]
            apmc_matches = list(dict.fromkeys(apmc_matches))
            if len(apmc_matches) == 1:
                apmc_id = apmc_matches[0]
            else:
                errors.append(f"Row {row_num}: Unknown APMC '{row.get('apmc', '')}'")
                continue
        district_id = district_lookup.get(row.get("district", "").lower()) if row.get("district") else None
        if district_id and district_id != apmc_district.get(apmc_id):
            errors.append(f"Row {row_num}: District '{row.get('district')}' does not match APMC")
            continue
        try:
            mn = float(row["min"])
            mx = float(row["max"])
            md = float(row["modal"])
            if mn < 0 or mx < mn or not (mn <= md <= mx):
                raise ValueError("Price range invalid (require 0 <= min <= modal <= max)")
            p_date = row["date"]
            if len(p_date) != 10 or p_date[4] != "-" or p_date[7] != "-":
                raise ValueError("Date must be YYYY-MM-DD")
            unit = row.get("unit") or "Quintal"
            src = row.get("source") or "CSV Import"
        except Exception as exc:
            errors.append(f"Row {row_num}: {exc}")
            continue

        res = upsert_crop_price(
            crop_id=crop_id,
            apmc_id=apmc_id,
            min_price=mn,
            max_price=mx,
            modal_price=md,
            unit=unit,
            price_date=p_date,
            admin_id=admin_id,
            source_label=src,
            is_sample_data=False,
            note="CSV bulk import",
        )
        imported += 1
        alerts_triggered += res["alerts_triggered"]

    return {
        "imported": imported,
        "errors": errors,
        "alerts_triggered": alerts_triggered,
    }
