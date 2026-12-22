"""
Rule-based entity extraction for crops, districts, APMCs, dates,
comparison signals, agricultural info categories, and scheme mentions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Optional

from assistant.date_utils import kolkata_today
from assistant.kannada_dictionary import (
    AGRI_CATEGORY_KEYWORDS,
    DATE_KEYWORDS,
    DictionarySnapshot,
)
from assistant.query_normalizer import NormalizedQuery
from assistant.synonym_matcher import (
    EntityMatch,
    find_apmc_match,
    find_crop_match,
    find_district_match,
)


@dataclass
class ExtractedEntities:
    crop: Optional[EntityMatch] = None
    district: Optional[EntityMatch] = None
    apmc: Optional[EntityMatch] = None
    target_date: Optional[str] = None
    date_label: Optional[str] = None
    is_historical_request: bool = False
    is_comparison_request: bool = False
    my_district_requested: bool = False
    agri_category: Optional[str] = None
    scheme_keywords: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "crop": self.crop.canonical_name_kn if self.crop else None,
            "crop_id": self.crop.entity_id if self.crop else None,
            "crop_score": self.crop.score if self.crop else None,
            "district": self.district.canonical_name_kn if self.district else None,
            "district_id": self.district.entity_id if self.district else None,
            "apmc": self.apmc.canonical_name_kn if self.apmc else None,
            "apmc_id": self.apmc.entity_id if self.apmc else None,
            "target_date": self.target_date,
            "date_label": self.date_label,
            "is_comparison_request": self.is_comparison_request,
            "my_district_requested": self.my_district_requested,
            "agri_category": self.agri_category,
            "scheme_keywords": self.scheme_keywords,
        }


def extract_entities(nq: NormalizedQuery, snap: DictionarySnapshot) -> ExtractedEntities:
    entities = ExtractedEntities()

    # 1. Crop, District, APMC
    entities.crop = find_crop_match(nq, snap)
    entities.apmc = find_apmc_match(nq, snap)
    entities.district = find_district_match(nq, snap)

    # If APMC matched and no explicit district, derive district from APMC
    if entities.apmc and not entities.district:
        apmc_row = snap.apmcs_by_id.get(entities.apmc.entity_id)
        if apmc_row:
            d_row = snap.districts_by_id.get(apmc_row["district_id"])
            if d_row:
                entities.district = EntityMatch(
                    entity_id=d_row["id"],
                    canonical_name_kn=d_row["name_kn"],
                    score=0.95,
                    matched_text=entities.apmc.matched_text,
                    match_type="derived_from_apmc",
                )

    # 2. Explicit "my district" request
    norm = nq.normalized_text
    if any(kw in norm for kw in ("ನನ್ನ ಜಿಲ್ಲೆ", "ನಮ್ಮ ಜಿಲ್ಲೆ", "my district", "local district")):
        entities.my_district_requested = True

    # 3. Date extraction (explicit YYYY-MM-DD or relative Kannada/English keywords)
    iso_match = re.search(r"\b(20\d{2}(?:-|/)\d{2}(?:-|/)\d{2})\b", nq.cleaned_text)
    dmy_alt_match = re.search(r"\b(\d{2}[/\.]\d{2}[/\.]20\d{2})\b", nq.cleaned_text)
    dmy_range_match = re.search(
        r"\b(\d{2}-\d{2}-20\d{2})\s*(?:ರಿಂದ|-)\s*(\d{2}-\d{2}-20\d{2})\b",
        nq.cleaned_text,
    )
    dmy_match = re.search(r"\b(\d{2}-\d{2}-20\d{2})\b", nq.cleaned_text)
    if dmy_range_match:
        try:
            start = datetime.strptime(dmy_range_match.group(1), "%d-%m-%Y").date().isoformat()
            end = datetime.strptime(dmy_range_match.group(2), "%d-%m-%Y").date().isoformat()
            entities.target_date = f"{start}:{end}"
            entities.date_label = f"{dmy_range_match.group(1)} ರಿಂದ {dmy_range_match.group(2)}"
        except ValueError:
            pass
    elif dmy_match:
        try:
            entities.target_date = datetime.strptime(dmy_match.group(1), "%d-%m-%Y").date().isoformat()
            entities.date_label = dmy_match.group(1)
            if entities.target_date < kolkata_today().isoformat():
                entities.is_historical_request = True
        except ValueError:
            pass
    elif dmy_alt_match:
        try:
            raw_date = dmy_alt_match.group(1)
            for date_format in ("%d/%m/%Y", "%d.%m.%Y"):
                try:
                    entities.target_date = datetime.strptime(raw_date, date_format).date().isoformat()
                    entities.date_label = raw_date
                    break
                except ValueError:
                    pass
            if entities.target_date and entities.target_date < kolkata_today().isoformat():
                entities.is_historical_request = True
        except ValueError:
            pass
    elif iso_match:
        raw_date = iso_match.group(1).replace("/", "-")
        try:
            entities.target_date = datetime.strptime(raw_date, "%Y-%m-%d").date().isoformat()
        except ValueError:
            entities.target_date = None
        entities.date_label = iso_match.group(1)
        if entities.target_date and entities.target_date < kolkata_today().isoformat():
            entities.is_historical_request = True
    today = kolkata_today()
    if not entities.target_date:
        today_terms = ("ಇಂದು", "ಇವತ್ತು", "today")
        yesterday_terms = ("ನಿನ್ನೆ", "yesterday")
        if (
            any(term in norm for term in today_terms)
            and any(term in norm for term in yesterday_terms)
            and any(term in norm for term in ("ಹೋಲಿಕೆ", "ಹೋಲಿಸಿ", "compare", "comparison"))
        ):
            entities.target_date = f"{(today - timedelta(days=1)).isoformat()}:{today.isoformat()}"
            entities.date_label = "ಇವತ್ತು ಮತ್ತು ನಿನ್ನೆ"
            entities.is_historical_request = True
        # Named ranges are parsed before individual relative keywords so phrases
        # such as "ಕಳೆದ 7 ದಿನಗಳು" do not collapse to a single relative date.
        elif re.search(r"ಕಳೆದ\s*(?:7|ಏಳು)\s*ದಿನಗಳ?", norm):
            entities.target_date = f"{(today - timedelta(days=6)).isoformat()}:{today.isoformat()}"
            entities.date_label = "ಕಳೆದ 7 ದಿನಗಳು"
            entities.is_historical_request = True
        elif "ಕಳೆದ ವಾರ" in norm:
            this_monday = today - timedelta(days=today.weekday())
            previous_monday = this_monday - timedelta(days=7)
            previous_sunday = this_monday - timedelta(days=1)
            entities.target_date = f"{previous_monday.isoformat()}:{previous_sunday.isoformat()}"
            entities.date_label = "ಕಳೆದ ವಾರ"
            entities.is_historical_request = True
        elif "ಕಳೆದ ತಿಂಗಳು" in norm:
            first_this_month = today.replace(day=1)
            last_previous_month = first_this_month - timedelta(days=1)
            first_previous_month = last_previous_month.replace(day=1)
            entities.target_date = f"{first_previous_month.isoformat()}:{last_previous_month.isoformat()}"
            entities.date_label = "ಕಳೆದ ತಿಂಗಳು"
            entities.is_historical_request = True
        elif "ಈ ತಿಂಗಳ" in norm or "ಈ ತಿಂಗಳು" in norm:
            entities.target_date = f"{today.replace(day=1).isoformat()}:{today.isoformat()}"
            entities.date_label = "ಈ ತಿಂಗಳು"
            entities.is_historical_request = True
    if not entities.target_date:
        for kw, offset in DATE_KEYWORDS.items():
            if kw in nq.tokens or kw in nq.stemmed_tokens or kw in norm:
                target = today + timedelta(days=offset)
                entities.target_date = target.isoformat()
                entities.date_label = kw
                if offset < 0:
                    entities.is_historical_request = True
                break

    if any(kw in norm for kw in ("ಇತಿಹಾಸ", "ಹಿಂದಿನ", "history", "historical", "trend", "ಬದಲಾವಣೆ", "ವಾರ")):
        entities.is_historical_request = True

    # 4. Comparison flag
    if any(kw in norm for kw in ("ಹೋಲಿಕೆ", "ಹೋಲಿಸಿ", "ವ್ಯತ್ಯಾಸ", "compare", "comparison", "difference", "ಎಲ್ಲಾ ಮಾರುಕಟ್ಟೆ")):
        entities.is_comparison_request = True

    # 5. Agricultural info category
    best_cat = None
    best_hits = 0
    for cat, keywords in AGRI_CATEGORY_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in norm)
        if hits > best_hits:
            best_hits = hits
            best_cat = cat
    entities.agri_category = best_cat

    # 6. Scheme keywords
    scheme_terms = (
        "ಪಿಎಂ ಕಿಸಾನ್", "pm kisan", "pmkisan",
        "ಫಸಲ್ ಬೀಮಾ", "ಬೆಳೆ ವಿಮೆ", "pmfby", "insurance",
        "ರೈತ ಸಿರಿ", "ಸಿರಿಧಾನ್ಯ", "raitha siri",
        "ಕೃಷಿ ಭಾಗ್ಯ", "krishi bhagya",
        "ಕಿಸಾನ್ ಕ್ರೆಡಿಟ್", "kcc",
        "ಮಣ್ಣಿನ ಆರೋಗ್ಯ", "soil health",
        "msp", "ಎಂಎಸ್ಪಿ", "ಬೆಂಬಲ ಬೆಲೆ",
    )
    entities.scheme_keywords = [kw for kw in scheme_terms if kw in norm]

    return entities
