"""District and APMC market validation models."""

from __future__ import annotations

from pydantic import BaseModel, Field


class DistrictCreateInput(BaseModel):
    name_en: str = Field(..., min_length=2, max_length=80)
    name_kn: str = Field(..., min_length=1, max_length=80)
    code: str = Field(..., min_length=2, max_length=12)
    region: str = Field(default="Karnataka", max_length=60)


class APMCCreateInput(BaseModel):
    district_id: int = Field(..., gt=0)
    name_en: str = Field(..., min_length=2, max_length=120)
    name_kn: str = Field(..., min_length=1, max_length=120)
    code: str = Field(..., min_length=2, max_length=24)
    address_kn: str = Field(default="", max_length=255)
    contact_phone: str = Field(default="", max_length=30)
    market_hours: str = Field(default="06:00 AM - 02:00 PM", max_length=60)
