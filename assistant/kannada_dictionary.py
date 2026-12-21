"""
Agricultural terminology, Kannada-English-Kanglish synonyms, and DB-backed
entity dictionary with automatic cache invalidation whenever admin updates data.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any

from database.db import get_cache_version, get_db

# Static Kannada & mixed-language intent keyword vocabularies
INTENT_KEYWORDS: dict[str, dict[str, float]] = {
    "current_crop_price": {
        "ಬೆಲೆ": 2.2, "ದರ": 2.2, "ಎಷ್ಟು": 1.6, "ಇಂದು": 1.2, "ಇವತ್ತು": 1.2,
        "ಮಾರಬಹುದು": 1.8, "ಮಾರಾಟ": 1.0, "ಹೇಳಿ": 0.6, "ತಿಳಿಸಿ": 0.6,
        "price": 2.2, "rate": 2.2, "cost": 1.8, "today": 1.2, "how much": 1.6,
    },
    "crop_price_by_district": {
        "ಜಿಲ್ಲೆ": 2.0, "ನನ್ನ ಜಿಲ್ಲೆ": 2.4, "district": 2.0, "my district": 2.4,
    },
    "apmc_specific_price": {
        "ಎಪಿಎಂಸಿ": 2.5, "ಮಾರುಕಟ್ಟೆ": 1.5, "ಯಾರ್ಡ್": 1.8, "apmc": 2.5, "market": 1.4,
    },
    "historical_crop_price": {
        "ನಿನ್ನೆ": 2.6, "ಮೊನ್ನೆ": 2.6, "ಹಿಂದಿನ": 2.5, "ಹಿಂದೆ": 2.0, "ವಾರ": 2.2,
        "ಇತಿಹಾಸ": 2.8, "ಹಳೇ": 2.2, "ಬದಲಾವಣೆ": 2.0, "ಹೆಚ್ಚಾಗಿದೆಯಾ": 2.0, "ಕಡಿಮೆಯಾಗಿದೆಯಾ": 2.0,
        "yesterday": 2.6, "history": 2.8, "historical": 2.8, "previous": 2.4,
        "trend": 2.4, "last week": 2.5, "past": 2.2,
    },
    "highest_market_price": {
        "ಹೆಚ್ಚಿನ": 4.2, "ಅತಿ ಹೆಚ್ಚು": 4.8, "ಗರಿಷ್ಠ": 4.5, "ಜಾಸ್ತಿ": 4.2, "ಎಲ್ಲಿ ಹೆಚ್ಚು": 4.8,
        "ಹೆಚ್ಚು": 3.5, "highest": 4.5, "max": 3.8, "maximum": 4.2, "top price": 4.6, "best price": 4.4,
    },
    "lowest_market_price": {
        "ಕಡಿಮೆ": 4.2, "ಅತಿ ಕಡಿಮೆ": 4.8, "ಕನಿಷ್ಠ": 4.5, "ಸ್ವಲ್ಪ": 1.2, "ಎಲ್ಲಿ ಕಡಿಮೆ": 4.8,
        "lowest": 4.5, "min": 3.8, "minimum": 4.2, "cheapest": 4.4,
    },
    "compare_crop_prices": {
        "ಹೋಲಿಕೆ": 3.2, "ಹೋಲಿಸಿ": 3.2, "ವ್ಯತ್ಯಾಸ": 2.8, "ಎಲ್ಲಾ ಮಾರುಕಟ್ಟೆ": 2.8,
        "ಬೇರೆ ಬೇರೆ": 2.2, "ಯಾವ ಮಾರುಕಟ್ಟೆ": 2.2, "compare": 3.2, "comparison": 3.2,
        "difference": 2.6, "all markets": 2.8, "across apmc": 3.0,
    },
    "crop_information": {
        "ಸಾಗುವಳಿ": 2.8, "ಬೆಳೆಯುವುದು": 2.8, "ಮಾಹಿತಿ": 1.6, "ಮಣ್ಣು": 2.5, "ನೀರಾವರಿ": 2.6,
        "ಗೊಬ್ಬರ": 2.6, "ರಸಗೊಬ್ಬರ": 2.8, "ಕೀಟ": 2.8, "ಹುಳು": 2.6, "ರೋಗ": 2.8,
        "ಕೊಯ್ಲು": 2.6, "ಸಂಗ್ರಹಣೆ": 2.6, "ಬೀಜ": 2.2, "ನಾಟಿ": 2.4, "ಮದ್ದು": 2.2,
        "cultivation": 2.8, "grow": 2.4, "soil": 2.5, "irrigation": 2.6,
        "fertilizer": 2.6, "pest": 2.8, "disease": 2.8, "harvest": 2.6, "storage": 2.6,
    },
    "agricultural_faq": {
        "ಎಂದರೇನು": 2.6, "ಯಾಕೆ": 2.2, "ಹೇಗೆ": 1.8, "ದಾಖಲೆ": 2.0, "ಮೋಡಲ್": 2.6,
        "faq": 2.8, "what is": 2.5, "how to": 2.0, "documents": 2.0, "fruits id": 2.6,
    },
    "government_scheme": {
        "ಯೋಜನೆ": 3.2, "ಯೋಜನೆಗಳು": 3.4, "ಸರ್ಕಾರಿ": 2.8, "ಸರ್ಕಾರ": 2.5, "ಸಬ್ಸಿಡಿ": 2.8,
        "ಸಹಾಯಧನ": 3.0, "ವಿಮೆ": 2.8, "ಬೆಳೆ ವಿಮೆ": 3.2, "ಕಿಸಾನ್": 3.0, "ಫಸಲ್": 3.0,
        "ರೈತ ಸಿರಿ": 3.2, "ಕೃಷಿ ಭಾಗ್ಯ": 3.2, "ನೀತಿ": 2.6, "ಎಂಎಸ್ಪಿ": 2.8, "ಬೆಂಬಲ ಬೆಲೆ": 3.0,
        "scheme": 3.2, "schemes": 3.4, "government": 2.6, "subsidy": 2.8, "yojana": 3.2,
        "insurance": 2.8, "pm kisan": 3.4, "pmfby": 3.4, "kcc": 3.0, "msp": 2.8, "policy": 2.6,
    },
    "market_information": {
        "ಮಾರುಕಟ್ಟೆ ಮಾಹಿತಿ": 3.0, "ವಿಳಾಸ": 2.5, "ಸಮಯ": 2.2, "ದೂರವಾಣಿ": 2.4,
        "ಯಾವ ಎಪಿಎಂಸಿ": 2.4, "ಮಾರುಕಟ್ಟೆಗಳು": 2.6, "apmc list": 2.8, "market hours": 2.6,
        "market info": 2.8, "address": 2.4, "contact": 2.2,
    },
    "help_navigation": {
        "ಸಹಾಯ": 3.0, "ಹೇಗೆ ಬಳಸುವುದು": 3.0, "ಏನು ಮಾಡಬಹುದು": 2.8, "ನಮಸ್ಕಾರ": 2.6,
        "ಹಲೋ": 2.6, "ಹಾಯ್": 2.6, "ಧನ್ಯವಾದ": 2.4, "ಮೆನು": 2.6,
        "help": 3.0, "hello": 2.6, "hi": 2.6, "guide": 2.4, "menu": 2.4, "thanks": 2.2,
    },
}

AGRI_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "cultivation": ("ಸಾಗುವಳಿ", "ಬೆಳೆಯುವುದು", "ನಾಟಿ", "ಬೀಜ", "cultivation", "sowing", "grow"),
    "soil": ("ಮಣ್ಣು", "ಉಳುಮೆ", "ಭೂಮಿ", "soil", "ph", "land"),
    "irrigation": ("ನೀರಾವರಿ", "ಹನಿ", "ನೀರು", "irrigation", "drip", "water"),
    "fertilizer": ("ಗೊಬ್ಬರ", "ರಸಗೊಬ್ಬರ", "ಯೂರಿಯಾ", "ಪೋಷಕಾಂಶ", "fertilizer", "npk", "manure"),
    "pest": ("ಕೀಟ", "ಹುಳು", "ಬಿಳಿನೊಣ", "ಬೇವು", "pest", "borer", "insect"),
    "disease": ("ರೋಗ", "ಮಚ್ಚೆ", "ಕೊಳೆ", "ಸುರುಳಿ", "disease", "blight", "blotch", "virus"),
    "harvest": ("ಕೊಯ್ಲು", "ಒಕ್ಕಣೆ", "ತೆನೆ", "harvest", "threshing"),
    "storage": ("ಸಂಗ್ರಹಣೆ", "ಗೋದಾಮು", "ಕ್ಯೂರಿಂಗ್", "storage", "warehouse"),
    "market_practices": ("ಮಾರಾಟ", "ಗ್ರೇಡಿಂಗ್", "ತೂಕ", "ಇ-ಹರಾಜು", "grading", "selling", "rems"),
}

DATE_KEYWORDS: dict[str, int] = {
    "ಇಂದು": 0, "ಇವತ್ತು": 0, "today": 0,
    "ನಿನ್ನೆ": -1, "yesterday": -1,
    "ಮೊನ್ನೆ": -2,
    "ವಾರ": -7, "week": -7,
}

# Common district & APMC aliases (Kannada inflections, English spellings, popular towns)
STATIC_DISTRICT_ALIASES: dict[str, list[str]] = {
    "Mysuru": ["ಮೈಸೂರು", "ಮೈಸೂರಿನ", "ಮೈಸೂರಿನಲ್ಲಿ", "mysuru", "mysore", "ಮೈಸೂರ"],
    "Bengaluru": ["ಬೆಂಗಳೂರು", "ಬೆಂಗಳೂರಿನ", "ಬೆಂಗಳೂರಿನಲ್ಲಿ", "bengaluru", "bangalore", "blr"],
    "Mandya": ["ಮಂಡ್ಯ", "ಮಂಡ್ಯದ", "ಮಂಡ್ಯದಲ್ಲಿ", "mandya"],
    "Shivamogga": ["ಶಿವಮೊಗ್ಗ", "ಶಿವಮೊಗ್ಗದ", "ಶಿವಮೊಗ್ಗದಲ್ಲಿ", "shivamogga", "shimoga"],
    "Belagavi": ["ಬೆಳಗಾವಿ", "ಬೆಳಗಾವಿಯ", "ಬೆಳಗಾವಿಯಲ್ಲಿ", "belagavi", "belgaum"],
    "Dharwad": ["ಧಾರವಾಡ", "ಧಾರವಾಡದ", "ಧಾರವಾಡದಲ್ಲಿ", "ಹುಬ್ಬಳ್ಳಿ", "ಹುಬ್ಬಳ್ಳಿಯ", "ಹುಬ್ಬಳ್ಳಿಯಲ್ಲಿ", "dharwad", "hubballi", "hubli"],
    "Hassan": ["ಹಾಸನ", "ಹಾಸನದ", "ಹಾಸನದಲ್ಲಿ", "hassan"],
    "Davanagere": ["ದಾವಣಗೆರೆ", "ದಾವಣಗೆರೆಯ", "ದಾವಣಗೆರೆಯಲ್ಲಿ", "davanagere", "davangere"],
    "Tumakuru": ["ತುಮಕೂರು", "ತುಮಕೂರಿನ", "ತುಮಕೂರಿನಲ್ಲಿ", "tumakuru", "tumkur"],
    "Kolar": ["ಕೋಲಾರ", "ಕೋಲಾರದ", "ಕೋಲಾರದಲ್ಲಿ", "kolar"],
}

STATIC_APMC_ALIASES: dict[str, list[str]] = {
    "APMC-MYS-01": ["ಬಂಡಿಪಾಳ್ಯ", "bandipalya", "ಮೈಸೂರು ಎಪಿಎಂಸಿ"],
    "APMC-MYS-02": ["ನಂಜನಗೂಡು", "nanjangud"],
    "APMC-BLR-01": ["ಯಶವಂತಪುರ", "yeshwanthpur", "yeshwantpur"],
    "APMC-BLR-02": ["ಬಿನ್ನಿ ಮಿಲ್", "binny mill"],
    "APMC-MND-01": ["ಮಂಡ್ಯ ಎಪಿಎಂಸಿ", "mandya apmc"],
    "APMC-SMG-01": ["ಶಿವಮೊಗ್ಗ ಎಪಿಎಂಸಿ", "shivamogga apmc"],
    "APMC-BGM-01": ["ಬೆಳಗಾವಿ ಎಪಿಎಂಸಿ", "belagavi apmc"],
    "APMC-DWD-01": ["ಅಮರಗೋಳ", "ಹುಬ್ಬಳ್ಳಿ ಎಪಿಎಂಸಿ", "amargol", "hubballi apmc"],
    "APMC-HSN-01": ["ಹಾಸನ ಎಪಿಎಂಸಿ", "hassan apmc"],
    "APMC-HSN-02": ["ಅರಸೀಕೆರೆ", "arsikere"],
    "APMC-DVG-01": ["ದಾವಣಗೆರೆ ಎಪಿಎಂಸಿ", "davanagere apmc"],
    "APMC-TMK-01": ["ತಿಪಟೂರು", "tiptur"],
    "APMC-TMK-02": ["ಬಟವಾಡಿ", "batawadi", "ತುಮಕೂರು ಎಪಿಎಂಸಿ"],
    "APMC-KLR-01": ["ಕೋಲಾರ ಎಪಿಎಂಸಿ", "kolar apmc"],
}

# STT / Voice common error correction dictionary (mistake -> canonical Kannada)
STT_CORRECTIONS: dict[str, str] = {
    "ತೊಮೆಟೊ": "ಟೊಮೇಟೊ",
    "ಟೊಮ್ಯಾಟೊ": "ಟೊಮೇಟೊ",
    "ಟೊಮೆಟೊ": "ಟೊಮೇಟೊ",
    "ಟೊಮೋಟೊ": "ಟೊಮೇಟೊ",
    "ತಮಾಟರ್": "ಟೊಮೇಟೊ",
    "ಇರುಳಿ": "ಈರುಳ್ಳಿ",
    "ಇರುಳ್ಳಿ": "ಈರುಳ್ಳಿ",
    "ನೀರುಳ್ಳಿ": "ಈರುಳ್ಳಿ",
    "ಅಲುಗಡ್ಡೆ": "ಆಲೂಗಡ್ಡೆ",
    "ಆಲುಗಡ್ಡೆ": "ಆಲೂಗಡ್ಡೆ",
    "ಬತ್ತ": "ಭತ್ತ",
    "ರಾಗೀ": "ರಾಗಿ",
    "ತೊಗರಿ ಬೇಳೆ": "ತೊಗರಿ",
    "ಮೆಕ್ಕೆ ಜೋಳ": "ಮೆಕ್ಕೆಜೋಳ",
    "ಮೆಣಸು": "ಹಸಿರು ಮೆಣಸಿನಕಾಯಿ",
    "ಶೇಂಗ": "ಶೇಂಗಾ",
    "ಅರಶಿನ": "ಅರಿಶಿನ",
    "ಶಿವಮೊಗ್ಗಾ": "ಶಿವಮೊಗ್ಗ",
    "ಮೈಸೂರ್": "ಮೈಸೂರು",
    "ಬೆಂಗಳೂರ್": "ಬೆಂಗಳೂರು",
    "ಹುಬ್ಳಿ": "ಹುಬ್ಬಳ್ಳಿ",
    "ಬೆಳಗಾವ್": "ಬೆಳಗಾವಿ",
    "ದಾವಣಗೆರೆ": "ದಾವಣಗೆರೆ",
    "ಎ ಪಿ ಎಂ ಸಿ": "ಎಪಿಎಂಸಿ",
    "ಎಪಿಎಂಸಿ": "ಎಪಿಎಂಸಿ",
}


@dataclass
class DictionarySnapshot:
    version: int
    crop_targets: dict[str, tuple[int, str]]
    crops_by_id: dict[int, dict[str, Any]]
    district_targets: dict[str, tuple[int, str]]
    districts_by_id: dict[int, dict[str, Any]]
    apmc_targets: dict[str, tuple[int, str]]
    apmcs_by_id: dict[int, dict[str, Any]]


_dict_lock = threading.Lock()
_cached_snapshot: DictionarySnapshot | None = None


def get_dictionary_snapshot() -> DictionarySnapshot:
    """Load crops, aliases, districts, and APMCs from SQLite; refresh automatically on admin updates."""
    global _cached_snapshot
    current_ver = get_cache_version()
    with _dict_lock:
        if _cached_snapshot is not None and _cached_snapshot.version == current_ver:
            return _cached_snapshot

        crop_targets: dict[str, tuple[int, str]] = {}
        crops_by_id: dict[int, dict[str, Any]] = {}
        district_targets: dict[str, tuple[int, str]] = {}
        districts_by_id: dict[int, dict[str, Any]] = {}
        apmc_targets: dict[str, tuple[int, str]] = {}
        apmcs_by_id: dict[int, dict[str, Any]] = {}

        with get_db() as conn:
            for row in conn.execute("SELECT * FROM crops").fetchall():
                c = dict(row)
                crops_by_id[c["id"]] = c
                crop_targets[c["name_en"].lower()] = (c["id"], c["name_kn"])
                crop_targets[c["name_kn"]] = (c["id"], c["name_kn"])

            for row in conn.execute(
                """
                SELECT ca.crop_id, ca.alias, c.name_kn
                FROM crop_aliases ca
                JOIN crops c ON c.id = ca.crop_id
                """
            ).fetchall():
                alias = row["alias"].strip()
                key = alias.lower() if alias.isascii() else alias
                crop_targets[key] = (row["crop_id"], row["name_kn"])

            for row in conn.execute("SELECT * FROM districts").fetchall():
                d = dict(row)
                districts_by_id[d["id"]] = d
                district_targets[d["name_en"].lower()] = (d["id"], d["name_kn"])
                district_targets[d["name_kn"]] = (d["id"], d["name_kn"])
                for alias in STATIC_DISTRICT_ALIASES.get(d["name_en"], []):
                    k = alias.lower() if alias.isascii() else alias
                    district_targets[k] = (d["id"], d["name_kn"])

            for row in conn.execute("SELECT * FROM apmc_markets").fetchall():
                a = dict(row)
                apmcs_by_id[a["id"]] = a
                apmc_targets[a["name_en"].lower()] = (a["id"], a["name_kn"])
                apmc_targets[a["name_kn"]] = (a["id"], a["name_kn"])
                apmc_targets[a["code"].lower()] = (a["id"], a["name_kn"])
                for alias in STATIC_APMC_ALIASES.get(a["code"], []):
                    k = alias.lower() if alias.isascii() else alias
                    apmc_targets[k] = (a["id"], a["name_kn"])

        _cached_snapshot = DictionarySnapshot(
            version=current_ver,
            crop_targets=crop_targets,
            crops_by_id=crops_by_id,
            district_targets=district_targets,
            districts_by_id=districts_by_id,
            apmc_targets=apmc_targets,
            apmcs_by_id=apmcs_by_id,
        )
        return _cached_snapshot
