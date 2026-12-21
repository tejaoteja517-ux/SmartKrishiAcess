"""
Signed cookie session management and role-based access helpers.
Farmer and Admin sessions use completely separate signed cookies and roles.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any, Optional

from fastapi import Request, Response

from config import settings
from database.db import get_db


def _sign(payload_b64: str) -> str:
    digest = hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        payload_b64.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def encode_session_token(data: dict[str, Any]) -> str:
    payload = dict(data)
    payload["exp"] = int(time.time()) + settings.SESSION_MAX_AGE_SECONDS
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = _sign(b64)
    return f"{b64}.{sig}"


def decode_session_token(token: Optional[str]) -> Optional[dict[str, Any]]:
    if not token or "." not in token:
        return None
    try:
        b64, sig = token.split(".", 1)
        expected_sig = _sign(b64)
        if not hmac.compare_digest(sig, expected_sig):
            return None
        padded = b64 + "=" * (-len(b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return payload
    except Exception:
        return None


def set_session_cookie(response: Response, cookie_name: str, payload: dict[str, Any]) -> None:
    token = encode_session_token(payload)
    response.set_cookie(
        key=cookie_name,
        value=token,
        max_age=settings.SESSION_MAX_AGE_SECONDS,
        httponly=True,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response, cookie_name: str) -> None:
    response.delete_cookie(key=cookie_name, path="/")


def get_current_farmer(request: Request) -> Optional[dict[str, Any]]:
    token = request.cookies.get(settings.SESSION_COOKIE_FARMER)
    payload = decode_session_token(token)
    if not payload or payload.get("role") != "farmer":
        return None
    farmer_id = payload.get("farmer_id")
    if not farmer_id:
        return None
    with get_db() as conn:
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
    return dict(row) if row else None


def get_current_admin(request: Request) -> Optional[dict[str, Any]]:
    token = request.cookies.get(settings.SESSION_COOKIE_ADMIN)
    payload = decode_session_token(token)
    if not payload or payload.get("role") not in ("admin", "superadmin"):
        return None
    admin_id = payload.get("admin_id")
    if not admin_id:
        return None
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT id, username, full_name, role, is_active
            FROM admin_users
            WHERE id = ? AND is_active = 1
            """,
            (admin_id,),
        ).fetchone()
    return dict(row) if row else None
