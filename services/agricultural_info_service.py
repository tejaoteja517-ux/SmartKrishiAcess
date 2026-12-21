"""
Database retrieval for crops, districts, APMCs, agricultural guides, FAQs,
government schemes, and policies.
"""

from __future__ import annotations

from typing import Any, Optional

from database.db import get_db


def list_districts() -> list[dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM districts ORDER BY name_en ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def list_apmcs(district_id: Optional[int] = None) -> list[dict[str, Any]]:
    with get_db() as conn:
        if district_id is not None:
            rows = conn.execute(
                """
                SELECT a.*, d.name_en AS district_en, d.name_kn AS district_kn
                FROM apmc_markets a
                JOIN districts d ON d.id = a.district_id
                WHERE a.district_id = ?
                ORDER BY a.name_en ASC
                """,
                (district_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT a.*, d.name_en AS district_en, d.name_kn AS district_kn
                FROM apmc_markets a
                JOIN districts d ON d.id = a.district_id
                ORDER BY d.name_en ASC, a.name_en ASC
                """
            ).fetchall()
    return [dict(r) for r in rows]


def list_crops() -> list[dict[str, Any]]:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM crops ORDER BY is_popular DESC, name_en ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_crop_detail(crop_id: int) -> Optional[dict[str, Any]]:
    with get_db() as conn:
        crop = conn.execute("SELECT * FROM crops WHERE id = ?", (crop_id,)).fetchone()
        if not crop:
            return None
        aliases = conn.execute(
            "SELECT alias, language FROM crop_aliases WHERE crop_id = ? ORDER BY language, alias",
            (crop_id,),
        ).fetchall()
        guides = conn.execute(
            "SELECT * FROM agricultural_info WHERE crop_id = ? ORDER BY id ASC",
            (crop_id,),
        ).fetchall()
        faqs = conn.execute(
            "SELECT * FROM agricultural_faqs WHERE crop_id = ? ORDER BY id ASC",
            (crop_id,),
        ).fetchall()
    data = dict(crop)
    data["aliases"] = [dict(a) for a in aliases]
    data["guides"] = [dict(g) for g in guides]
    data["faqs"] = [dict(f) for f in faqs]
    return data


def list_agricultural_info(
    category: Optional[str] = None,
    crop_id: Optional[int] = None,
    search: Optional[str] = None,
) -> list[dict[str, Any]]:
    clauses = ["1=1"]
    params: list[Any] = []
    if category and category != "all":
        clauses.append("ai.category = ?")
        params.append(category)
    if crop_id is not None:
        clauses.append("ai.crop_id = ?")
        params.append(crop_id)
    if search and search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(ai.title_kn LIKE ? OR ai.title_en LIKE ? OR ai.keywords LIKE ? OR ai.content_kn LIKE ?)")
        params.extend([like, like, like, like])

    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT ai.*, c.name_kn AS crop_kn, c.name_en AS crop_en
            FROM agricultural_info ai
            LEFT JOIN crops c ON c.id = ai.crop_id
            WHERE {' AND '.join(clauses)}
            ORDER BY ai.id ASC
            """,
            tuple(params),
        ).fetchall()
    return [dict(r) for r in rows]


def list_faqs(category: Optional[str] = None, search: Optional[str] = None) -> list[dict[str, Any]]:
    clauses = ["1=1"]
    params: list[Any] = []
    if category and category != "all":
        clauses.append("f.category = ?")
        params.append(category)
    if search and search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(f.question_kn LIKE ? OR f.question_en LIKE ? OR f.answer_kn LIKE ? OR f.keywords LIKE ?)")
        params.extend([like, like, like, like])

    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT f.*, c.name_kn AS crop_kn, c.name_en AS crop_en
            FROM agricultural_faqs f
            LEFT JOIN crops c ON c.id = f.crop_id
            WHERE {' AND '.join(clauses)}
            ORDER BY f.id ASC
            """,
            tuple(params),
        ).fetchall()
    return [dict(r) for r in rows]


def list_schemes(category: Optional[str] = None, active_only: bool = True) -> list[dict[str, Any]]:
    clauses = ["1=1"]
    params: list[Any] = []
    if active_only:
        clauses.append("is_active = 1")
    if category and category != "all":
        clauses.append("category = ?")
        params.append(category)
    with get_db() as conn:
        rows = conn.execute(
            f"SELECT * FROM government_schemes WHERE {' AND '.join(clauses)} ORDER BY id ASC",
            tuple(params),
        ).fetchall()
    return [dict(r) for r in rows]


def list_policies(active_only: bool = True) -> list[dict[str, Any]]:
    with get_db() as conn:
        where = "WHERE is_active = 1" if active_only else ""
        rows = conn.execute(
            f"SELECT * FROM government_policies {where} ORDER BY id ASC"
        ).fetchall()
    return [dict(r) for r in rows]
