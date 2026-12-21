"""Daily crop price and alert validation models."""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator


class PriceUpsertInput(BaseModel):
    crop_id: int = Field(..., gt=0)
    apmc_id: int = Field(..., gt=0)
    min_price: float = Field(..., ge=0)
    max_price: float = Field(..., ge=0)
    modal_price: float = Field(..., ge=0)
    unit: str = Field(default="Quintal", min_length=1, max_length=30)
    price_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    source_label: str = Field(default="Admin Manual Entry", max_length=120)
    is_sample_data: bool = False
    note: str = Field(default="", max_length=250)

    @model_validator(mode="after")
    def validate_price_bounds(self) -> "PriceUpsertInput":
        if self.max_price < self.min_price:
            raise ValueError("ಗರಿಷ್ಠ ಬೆಲೆ ಕನಿಷ್ಠ ಬೆಲೆಗಿಂತ ಕಡಿಮೆ ಇರಬಾರದು (Max price cannot be less than Min price).")
        if not (self.min_price <= self.modal_price <= self.max_price):
            raise ValueError("ಮೋಡಲ್ ಬೆಲೆ ಕನಿಷ್ಠ ಮತ್ತು ಗರಿಷ್ಠ ಬೆಲೆಯ ನಡುವೆ ಇರಬೇಕು (Modal price must be between Min and Max).")
        return self


class PriceAlertCreateInput(BaseModel):
    crop_id: int = Field(..., gt=0)
    apmc_id: int | None = None
    district_id: int | None = None
    target_modal_price: float = Field(..., gt=0)
