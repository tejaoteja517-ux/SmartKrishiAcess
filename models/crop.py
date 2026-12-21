"""Crop and alias validation models."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CropCreateInput(BaseModel):
    name_en: str = Field(..., min_length=2, max_length=80)
    name_kn: str = Field(..., min_length=1, max_length=80)
    category_en: str = Field(default="Vegetables", max_length=50)
    category_kn: str = Field(default="ತರಕಾರಿಗಳು", max_length=50)
    default_unit: str = Field(default="Quintal", max_length=30)
    image_path: str = Field(default="/static/images/crops/default_crop.svg", max_length=255)
    description_kn: str = Field(default="", max_length=1000)
    description_en: str = Field(default="", max_length=1000)
    is_popular: bool = False


class CropAliasInput(BaseModel):
    crop_id: int = Field(..., gt=0)
    alias: str = Field(..., min_length=1, max_length=80)
    language: str = Field(default="kn", pattern="^(kn|en|mixed)$")
    alias_type: str = Field(default="synonym", max_length=30)
