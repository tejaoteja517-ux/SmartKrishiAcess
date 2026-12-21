"""Farmer validation models."""

from __future__ import annotations

import re
from pydantic import BaseModel, Field, field_validator


class FarmerLoginInput(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    mobile: str = Field(..., min_length=10, max_length=15)
    district_id: int = Field(..., gt=0)

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("ರೈತರ ಹೆಸರು ಕನಿಷ್ಠ 2 ಅಕ್ಷರಗಳಿರಬೇಕು (Name must be at least 2 characters).")
        return cleaned

    @field_validator("mobile")
    @classmethod
    def validate_mobile(cls, v: str) -> str:
        digits = re.sub(r"\D", "", v)
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        if not re.fullmatch(r"[6-9]\d{9}", digits):
            raise ValueError("ದಯವಿಟ್ಟು ಮಾನ್ಯವಾದ 10 ಅಂಕಿಯ ಭಾರತೀಯ ಮೊಬೈಲ್ ಸಂಖ್ಯೆಯನ್ನು ನಮೂದಿಸಿ (Enter valid 10-digit mobile starting 6-9).")
        return digits
