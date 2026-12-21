"""Asia/Kolkata date helpers for the assistant."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo


KOLKATA_TZ = ZoneInfo("Asia/Kolkata")


def kolkata_today() -> date:
    return datetime.now(KOLKATA_TZ).date()
