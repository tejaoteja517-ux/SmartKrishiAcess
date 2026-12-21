"""
Idempotent database seeding with realistic Karnataka districts, APMC markets,
crops, multilingual aliases, multi-day sample prices, agricultural info, FAQs,
government schemes, policies, and default admin/demo farmer accounts.

NOTE: All seeded market prices are clearly marked `is_sample_data = 1` and
`Demo Sample Dataset` so they are never misrepresented as live government feeds.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Optional

import bcrypt

from config import settings
from database.db import bump_cache_version, get_db, init_schema


def hash_password(plain_password: str) -> str:
    return bcrypt.hashpw(plain_password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def seed_database(db_path: Optional[Path] = None, force_prices: bool = False) -> None:
    """Initialize schema and seed reference & demo records idempotently."""
    init_schema(db_path)

    today = date.today()
    d_today = today.isoformat()
    d_yest = (today - timedelta(days=1)).isoformat()
    d_3ago = (today - timedelta(days=3)).isoformat()
    d_7ago = (today - timedelta(days=7)).isoformat()

    with get_db(db_path) as conn:
        # 1. Data sources
        sources = [
            ("Demo Sample Dataset", "sample", "", "ಶೈಕ್ಷಣಿಕ ಪ್ರದರ್ಶನಕ್ಕಾಗಿ ಮಾದರಿ ದರ ಮಾಹಿತಿ (Sample Data)", 1),
            ("Admin Manual Entry", "admin", "", "ನಿರ್ವಾಹಕರಿಂದ ನೇರವಾಗಿ ನಮೂದಿಸಲಾದ ದರ", 0),
            ("CSV Import", "csv", "", "CSV ಕಡತದಿಂದ ಆಮದು ಮಾಡಲಾದ ದರ ಮಾಹಿತಿ", 0),
            ("Karnataka Raitha Mitra Portal", "official_reference", "https://raitamitra.karnataka.gov.in/", "ಕರ್ನಾಟಕ ಕೃಷಿ ಇಲಾಖೆ ಅಧಿಕೃತ ಜಾಲತಾಣ", 0),
        ]
        for name, stype, url, desc, is_sample in sources:
            conn.execute(
                """
                INSERT OR IGNORE INTO data_sources (name, source_type, url, description_kn, is_sample)
                VALUES (?, ?, ?, ?, ?)
                """,
                (name, stype, url, desc, is_sample),
            )

        sample_source_row = conn.execute(
            "SELECT id FROM data_sources WHERE name = ?", ("Demo Sample Dataset",)
        ).fetchone()
        sample_source_id = sample_source_row["id"] if sample_source_row else None

        # 2. Admin user
        existing_admin = conn.execute(
            "SELECT id FROM admin_users WHERE username = ?", (settings.DEFAULT_ADMIN_USERNAME,)
        ).fetchone()
        if not existing_admin:
            conn.execute(
                """
                INSERT INTO admin_users (username, full_name, password_hash, role, is_active)
                VALUES (?, ?, ?, 'superadmin', 1)
                """,
                (
                    settings.DEFAULT_ADMIN_USERNAME,
                    "Krishi Portal Administrator",
                    hash_password(settings.DEFAULT_ADMIN_INITIAL_PASS),
                ),
            )

        # 3. Districts (Karnataka)
        districts_data = [
            ("Mysuru", "ಮೈಸೂರು", "MYS", "South Karnataka"),
            ("Bengaluru", "ಬೆಂಗಳೂರು", "BLR", "South Karnataka"),
            ("Mandya", "ಮಂಡ್ಯ", "MND", "South Karnataka"),
            ("Shivamogga", "ಶಿವಮೊಗ್ಗ", "SMG", "Malnad"),
            ("Belagavi", "ಬೆಳಗಾವಿ", "BGM", "North Karnataka"),
            ("Dharwad", "ಧಾರವಾಡ", "DWD", "North Karnataka"),
            ("Hassan", "ಹಾಸನ", "HSN", "South Karnataka"),
            ("Davanagere", "ದಾವಣಗೆರೆ", "DVG", "Central Karnataka"),
            ("Tumakuru", "ತುಮಕೂರು", "TMK", "Central Karnataka"),
            ("Kolar", "ಕೋಲಾರ", "KLR", "South Karnataka"),
        ]
        for name_en, name_kn, code, region in districts_data:
            conn.execute(
                """
                INSERT OR IGNORE INTO districts (name_en, name_kn, code, region)
                VALUES (?, ?, ?, ?)
                """,
                (name_en, name_kn, code, region),
            )

        district_map = {
            r["name_en"]: r["id"]
            for r in conn.execute("SELECT id, name_en FROM districts").fetchall()
        }

        # 4. APMC Markets
        apmc_data = [
            ("Mysuru", "Bandipalya APMC Mysuru", "ಬಂಡಿಪಾಳ್ಯ ಎಪಿಎಂಸಿ ಮೈಸೂರು", "APMC-MYS-01", "ಬಂಡಿಪಾಳ್ಯ, ನಂಜನಗೂಡು ರಸ್ತೆ, ಮೈಸೂರು", "0821-2441122"),
            ("Mysuru", "Nanjangud APMC", "ನಂಜನಗೂಡು ಎಪಿಎಂಸಿ", "APMC-MYS-02", "ಮಾರುಕಟ್ಟೆ ರಸ್ತೆ, ನಂಜನಗೂಡು, ಮೈಸೂರು ಜಿಲ್ಲೆ", "08221-226310"),
            ("Bengaluru", "Yeshwanthpur APMC Bengaluru", "ಯಶವಂತಪುರ ಎಪಿಎಂಸಿ ಬೆಂಗಳೂರು", "APMC-BLR-01", "ಯಶವಂತಪುರ, ಬೆಂಗಳೂರು", "080-23371200"),
            ("Bengaluru", "Binny Mill Krishi Market", "ಬಿನ್ನಿ ಮಿಲ್ ಕೃಷಿ ಮಾರುಕಟ್ಟೆ", "APMC-BLR-02", "ಮೈಸೂರು ರಸ್ತೆ, ಬೆಂಗಳೂರು", "080-26701122"),
            ("Mandya", "Mandya APMC Market", "ಮಂಡ್ಯ ಎಪಿಎಂಸಿ ಮಾರುಕಟ್ಟೆ", "APMC-MND-01", "ಎಂ.ಸಿ. ರಸ್ತೆ, ಮಂಡ್ಯ", "08232-224455"),
            ("Shivamogga", "Shivamogga APMC Market", "ಶಿವಮೊಗ್ಗ ಎಪಿಎಂಸಿ ಮಾರುಕಟ್ಟೆ", "APMC-SMG-01", "ಸಾಗರ ರಸ್ತೆ, ಶಿವಮೊಗ್ಗ", "08182-255110"),
            ("Belagavi", "Belagavi APMC Market", "ಬೆಳಗಾವಿ ಎಪಿಎಂಸಿ ಮಾರುಕಟ್ಟೆ", "APMC-BGM-01", "ಕಂಗ್ರಾಳಿ ರಸ್ತೆ, ಬೆಳಗಾವಿ", "0831-2472211"),
            ("Dharwad", "Hubballi Amargol APMC", "ಹುಬ್ಬಳ್ಳಿ ಅಮರಗೋಳ ಎಪಿಎಂಸಿ", "APMC-DWD-01", "ಅಮರಗೋಳ, ಹುಬ್ಬಳ್ಳಿ-ಧಾರವಾಡ", "0836-2223344"),
            ("Hassan", "Hassan APMC Market", "ಹಾಸನ ಎಪಿಎಂಸಿ ಮಾರುಕಟ್ಟೆ", "APMC-HSN-01", "ಬಿ.ಎಂ. ರಸ್ತೆ, ಹಾಸನ", "08172-268899"),
            ("Hassan", "Arsikere Coconut APMC", "ಅರಸೀಕೆರೆ ತೆಂಗು ಎಪಿಎಂಸಿ", "APMC-HSN-02", "ಟಿಪ್ಪು ನಗರ ರಸ್ತೆ, ಅರಸೀಕೆರೆ", "08174-232100"),
            ("Davanagere", "Davanagere APMC Market", "ದಾವಣಗೆರೆ ಎಪಿಎಂಸಿ ಮಾರುಕಟ್ಟೆ", "APMC-DVG-01", "ಪಿ.ಬಿ. ರಸ್ತೆ, ದಾವಣಗೆರೆ", "08192-235566"),
            ("Tumakuru", "Tiptur Copra & Agri APMC", "ತಿಪಟೂರು ಕೊಬ್ಬರಿ ಮತ್ತು ಕೃಷಿ ಎಪಿಎಂಸಿ", "APMC-TMK-01", "ಬಿ.ಎಚ್. ರಸ್ತೆ, ತಿಪಟೂರು, ತುಮಕೂರು", "08134-251233"),
            ("Tumakuru", "Tumakuru Batawadi APMC", "ತುಮಕೂರು ಬಟವಾಡಿ ಎಪಿಎಂಸಿ", "APMC-TMK-02", "ಬಟವಾಡಿ, ತುಮಕೂರು", "0816-2281400"),
            ("Kolar", "Kolar Tomato & Veg APMC", "ಕೋಲಾರ ಟೊಮೇಟೊ ಮತ್ತು ತರಕಾರಿ ಎಪಿಎಂಸಿ", "APMC-KLR-01", "ರಾಷ್ಟ್ರೀಯ ಹೆದ್ದಾರಿ-75, ಕೋಲಾರ", "08152-222789"),
        ]
        for dist_en, name_en, name_kn, code, addr, phone in apmc_data:
            conn.execute(
                """
                INSERT OR IGNORE INTO apmc_markets (district_id, name_en, name_kn, code, address_kn, contact_phone)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (district_map[dist_en], name_en, name_kn, code, addr, phone),
            )

        apmc_map = {
            r["code"]: (r["id"], r["district_id"])
            for r in conn.execute("SELECT id, code, district_id FROM apmc_markets").fetchall()
        }

        # 5. Crops + Aliases (Kannada, English, Kanglish, STT phonetic variations)
        crops_data = [
            ("Tomato", "ಟೊಮೇಟೊ", "Vegetables", "ತರಕಾರಿಗಳು", "Quintal", "/static/images/crops/tomato.svg",
             "ಕರ್ನಾಟಕದ ಪ್ರಮುಖ ತರಕಾರಿ ಬೆಳೆ. ಕೋಲಾರ, ಮೈಸೂರು, ಬೆಂಗಳೂರು ಮತ್ತು ಮಂಡ್ಯ ಜಿಲ್ಲೆಗಳಲ್ಲಿ ವ್ಯಾಪಕವಾಗಿ ಬೆಳೆಯಲಾಗುತ್ತದೆ.",
             "Major vegetable crop grown widely in Kolar, Mysuru, Bengaluru, and Mandya.", 1,
             ["ಟೊಮೇಟೊ", "ಟೊಮೆಟೊ", "ಟೊಮ್ಯಾಟೊ", "ಟೊಮೋಟೊ", "ಟೊಮೇಟೋ", "ತೊಮೆಟೊ", "tomato", "tamatar", "tometo", "tomoto", "ಟೊಮ್ಯಾಟೋ"]),
            ("Onion", "ಈರುಳ್ಳಿ", "Vegetables", "ತರಕಾರಿಗಳು", "Quintal", "/static/images/crops/onion.svg",
             "ಉತ್ತರ ಮತ್ತು ಮಧ್ಯ ಕರ್ನಾಟಕದ ಪ್ರಮುಖ ವಾಣಿಜ್ಯ ತರಕಾರಿ ಬೆಳೆ. ಹುಬ್ಬಳ್ಳಿ, ದಾವಣಗೆರೆ ಮತ್ತು ಬೆಳಗಾವಿ ಪ್ರಮುಖ ಮಾರುಕಟ್ಟೆಗಳು.",
             "Key commercial vegetable crop traded heavily in Hubballi, Davanagere, Belagavi, and Bengaluru.", 1,
             ["ಈರುಳ್ಳಿ", "ಇರುಳ್ಳಿ", "ಉಳ್ಳಾಗಡ್ಡಿ", "ನೀರುಳ್ಳಿ", "ಇರುಳಿ", "onion", "ullagaddi", "irulli", "eerulli", "pyaz"]),
            ("Potato", "ಆಲೂಗಡ್ಡೆ", "Vegetables", "ತರಕಾರಿಗಳು", "Quintal", "/static/images/crops/potato.svg",
             "ಹಾಸನ, ಕೋಲಾರ ಮತ್ತು ಬೆಳಗಾವಿ ಜಿಲ್ಲೆಗಳಲ್ಲಿ ಹೆಚ್ಚಾಗಿ ಬೆಳೆಯುವ ಗಡ್ಡೆ ಬೆಳೆ.",
             "Tuber crop predominantly cultivated in Hassan, Kolar, and Belagavi districts.", 1,
             ["ಆಲೂಗಡ್ಡೆ", "ಆಲೂ", "ಅಲುಗಡ್ಡೆ", "ಆಲುಗಡ್ಡೆ", "ಬಟಾಟೆ", "potato", "aloo", "alugadde", "batate"]),
            ("Paddy", "ಭತ್ತ", "Cereals", "ಧಾನ್ಯಗಳು", "Quintal", "/static/images/crops/paddy.svg",
             "ಮೈಸೂರು, ಮಂಡ್ಯ, ಶಿವಮೊಗ್ಗ ಮತ್ತು ದಾವಣಗೆರೆ ನೀರಾವರಿ ಪ್ರದೇಶಗಳ ಪ್ರಮುಖ ಆಹಾರ ಬೆಳೆ.",
             "Staple cereal crop across irrigated belts of Mandya, Mysuru, Shivamogga, and Davanagere.", 1,
             ["ಭತ್ತ", "ಬತ್ತ", "ಅಕ್ಕಿ", "ನೆಲ್ಲು", "ಸೋನಾ ಮಸೂರಿ", "paddy", "rice", "bhatta", "batta", "akki"]),
            ("Ragi", "ರಾಗಿ", "Millets", "ಸಿರಿಧಾನ್ಯಗಳು", "Quintal", "/static/images/crops/ragi.svg",
             "ದಕ್ಷಿಣ ಕರ್ನಾಟಕದ ಪೌಷ್ಟಿಕಾಂಶಭರಿತ ಪ್ರಮುಖ ಮಳೆ ಆಧಾರಿತ ಸಿರಿಧಾನ್ಯ ಬೆಳೆ.",
             "Nutritious rainfed millet staple across Southern Karnataka.", 1,
             ["ರಾಗಿ", "ರಾಗೀ", "ragi", "finger millet", "millet"]),
            ("Maize", "ಮೆಕ್ಕೆಜೋಳ", "Cereals", "ಧಾನ್ಯಗಳು", "Quintal", "/static/images/crops/maize.svg",
             "ದಾವಣಗೆರೆ, ಹಾವೇರಿ, ಬೆಳಗಾವಿ ಮತ್ತು ಮೈಸೂರು ಭಾಗಗಳಲ್ಲಿ ಬೆಳೆಯುವ ಪ್ರಮುಖ ಧಾನ್ಯ ಬೆಳೆ.",
             "Major cereal crop across Davanagere, Belagavi, and Mysuru.", 1,
             ["ಮೆಕ್ಕೆಜೋಳ", "ಜೋಳ", "ಮೆಕ್ಕೆ ಜೋಳ", "ಮುಸುಕಿನ ಜೋಳ", "maize", "corn", "mekkejola", "jola"]),
            ("Tur Dal", "ತೊಗರಿ", "Pulses", "ಬೇಳೆಕಾಳುಗಳು", "Quintal", "/static/images/crops/tur_dal.svg",
             "ಪ್ರೋಟೀನ್ ಸಮೃದ್ಧ ಬೇಳೆಕಾಳು ಬೆಳೆ; ಉತ್ತರ ಕರ್ನಾಟಕ ಮತ್ತು ಒಣಭೂಮಿ ಪ್ರದೇಶಗಳಲ್ಲಿ ಪ್ರಮುಖವಾಗಿದೆ.",
             "Protein-rich pulse crop important in North Karnataka and dryland farming.", 0,
             ["ತೊಗರಿ", "ತೊಗರಿ ಬೇಳೆ", "ತೊಗರಿಕಾಳು", "tur", "tur dal", "toor dal", "red gram", "togari"]),
            ("Groundnut", "ಕಡಲೆಕಾಯಿ", "Oilseeds", "ಎಣ್ಣೆಕಾಳುಗಳು", "Quintal", "/static/images/crops/groundnut.svg",
             "ತುಮಕೂರು, ಚಿತ್ರದುರ್ಗ ಮತ್ತು ಧಾರವಾಡ ಭಾಗಗಳಲ್ಲಿ ಬೆಳೆಯುವ ಪ್ರಮುಖ ಎಣ್ಣೆಕಾಳು ಬೆಳೆ.",
             "Important oilseed crop in Tumakuru and Dharwad.", 0,
             ["ಕಡಲೆಕಾಯಿ", "ಶೇಂಗಾ", "ನೆಲಗಡಲೆ", "ಶೇಂಗ", "ಕಡಲೆ", "groundnut", "peanut", "shenga", "kadalekai"]),
            ("Green Chilli", "ಹಸಿರು ಮೆಣಸಿನಕಾಯಿ", "Spices", "ಮಸಾಲೆ ಪದಾರ್ಥಗಳು", "Quintal", "/static/images/crops/chilli.svg",
             "ಬೆಳಗಾವಿ, ಕೋಲಾರ, ಧಾರವಾಡ ಮತ್ತು ಮೈಸೂರು ಜಿಲ್ಲೆಗಳಲ್ಲಿ ಬೆಳೆಯುವ ಪ್ರಮುಖ ಮಸಾಲೆ ತರಕಾರಿ.",
             "High-demand spice crop across Belagavi, Dharwad, Kolar, and Mysuru.", 1,
             ["ಹಸಿರು ಮೆಣಸಿನಕಾಯಿ", "ಮೆಣಸಿನಕಾಯಿ", "ಮೆಣಸು", "ಹಸಿ ಮೆಣಸು", "chilli", "green chilli", "mirchi", "menasinakai"]),
            ("Coconut", "ತೆಂಗಿನಕಾಯಿ", "Plantation", "ತೋಟಗಾರಿಕೆ ಬೆಳೆಗಳು", "Quintal", "/static/images/crops/coconut.svg",
             "ತುಮಕೂರು, ಹಾಸನ, ಮಂಡ್ಯ ಮತ್ತು ಮೈಸೂರು ಜಿಲ್ಲೆಗಳ ಪ್ರಮುಖ ತೋಟಗಾರಿಕೆ ಬೆಳೆ.",
             "Major plantation crop in Tumakuru, Hassan, Mandya, and Mysuru.", 0,
             ["ತೆಂಗಿನಕಾಯಿ", "ತೆಂಗು", "ಕೊಬ್ಬರಿ", "ಕಾಯಿ", "coconut", "copra", "tengu", "tenginakai"]),
            ("Cotton", "ಹತ್ತಿ", "Commercial", "ವಾಣಿಜ್ಯ ಬೆಳೆಗಳು", "Quintal", "/static/images/crops/cotton.svg",
             "ಧಾರವಾಡ, ಬೆಳಗಾವಿ ಮತ್ತು ದಾವಣಗೆರೆ ಕಪ್ಪು ಮಣ್ಣಿನ ಪ್ರದೇಶಗಳ ಪ್ರಮುಖ ವಾಣಿಜ್ಯ ಬೆಳೆ.",
             "Major commercial fibre crop in black soil regions of Dharwad, Belagavi, and Davanagere.", 0,
             ["ಹತ್ತಿ", "ಹತ್ತೀ", "cotton", "hatti"]),
            ("Turmeric", "ಅರಿಶಿನ", "Spices", "ಮಸಾಲೆ ಪದಾರ್ಥಗಳು", "Quintal", "/static/images/crops/turmeric.svg",
             "ಚಾಮರಾಜನಗರ, ಮೈಸೂರು ಮತ್ತು ಬೆಳಗಾವಿ ಭಾಗಗಳಲ್ಲಿ ಬೆಳೆಯುವ ಔಷಧೀಯ ಮಸಾಲೆ ಬೆಳೆ.",
             "High-value spice crop grown in Mysuru and Belagavi.", 0,
             ["ಅರಿಶಿನ", "ಅರಶಿನ", "ಹಳದಿ", "turmeric", "arishina", "haldi"]),
            ("Banana", "ಬಾಳೆಹಣ್ಣು", "Fruits", "ಹಣ್ಣುಗಳು", "Quintal", "/static/images/crops/banana.svg",
             "ಮೈಸೂರು, ಮಂಡ್ಯ, ಶಿವಮೊಗ್ಗ ಮತ್ತು ಬೆಂಗಳೂರು ಸುತ್ತಮುತ್ತಲಿನ ಪ್ರಮುಖ ಹಣ್ಣಿನ ಬೆಳೆ.",
             "Major fruit crop grown across Mysuru, Mandya, and Shivamogga.", 0,
             ["ಬಾಳೆಹಣ್ಣು", "ಬಾಳೆ", "ಬಾಳೆಕಾಯಿ", "ಏಲಕ್ಕಿ ಬಾಳೆ", "banana", "balehannu", "bale"]),
            ("Jaggery", "ಬೆಲ್ಲ", "Commercial", "ವಾಣಿಜ್ಯ ಬೆಳೆಗಳು", "Quintal", "/static/images/crops/jaggery.svg",
             "ಮಂಡ್ಯ ಮತ್ತು ಬೆಳಗಾವಿ ಕಬ್ಬು ಬೆಳೆಯುವ ಪ್ರದೇಶಗಳ ಪ್ರಮುಖ ಮೌಲ್ಯವರ್ಧಿತ ಉತ್ಪನ್ನ.",
             "Key value-added sugarcane product in Mandya and Belagavi.", 0,
             ["ಬೆಲ್ಲ", "ಕಬ್ಬು", "ಕಬ್ಬಿನ ಬೆಲ್ಲ", "jaggery", "sugarcane", "bella", "kabbu"]),
        ]

        for name_en, name_kn, cat_en, cat_kn, unit, img, desc_kn, desc_en, pop, aliases in crops_data:
            conn.execute(
                """
                INSERT OR IGNORE INTO crops
                    (name_en, name_kn, category_en, category_kn, default_unit, image_path, description_kn, description_en, is_popular)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (name_en, name_kn, cat_en, cat_kn, unit, img, desc_kn, desc_en, pop),
            )
            crop_row = conn.execute("SELECT id FROM crops WHERE name_en = ?", (name_en,)).fetchone()
            crop_id = crop_row["id"]
            for alias in aliases:
                lang = "en" if alias.isascii() else "kn"
                conn.execute(
                    """
                    INSERT OR IGNORE INTO crop_aliases (crop_id, alias, language, alias_type)
                    VALUES (?, ?, ?, 'synonym')
                    """,
                    (crop_id, alias.lower().strip(), lang),
                )

        crop_map = {
            r["name_en"]: r["id"]
            for r in conn.execute("SELECT id, name_en FROM crops").fetchall()
        }

        # 6. Daily Crop Prices (only seed if empty or forced)
        existing_price_count = conn.execute("SELECT COUNT(*) AS cnt FROM daily_crop_prices").fetchone()["cnt"]
        if existing_price_count == 0 or force_prices:
            # (crop_en, apmc_code, min_today, max_today, modal_today)
            base_prices = [
                ("Tomato", "APMC-MYS-01", 1600, 2400, 2050),
                ("Tomato", "APMC-MYS-02", 1500, 2250, 1900),
                ("Tomato", "APMC-BLR-01", 1800, 2650, 2300),
                ("Tomato", "APMC-KLR-01", 1950, 2900, 2550),
                ("Tomato", "APMC-MND-01", 1550, 2200, 1850),
                ("Tomato", "APMC-SMG-01", 1700, 2450, 2100),
                ("Tomato", "APMC-HSN-01", 1650, 2350, 1980),

                ("Onion", "APMC-MYS-01", 2100, 2950, 2600),
                ("Onion", "APMC-BLR-01", 2300, 3200, 2850),
                ("Onion", "APMC-DWD-01", 2400, 3400, 2950),
                ("Onion", "APMC-BGM-01", 2200, 3100, 2700),
                ("Onion", "APMC-DVG-01", 2050, 2900, 2500),
                ("Onion", "APMC-SMG-01", 2150, 2850, 2550),

                ("Potato", "APMC-HSN-01", 1900, 2650, 2350),
                ("Potato", "APMC-BLR-01", 2100, 2850, 2500),
                ("Potato", "APMC-KLR-01", 2000, 2750, 2420),
                ("Potato", "APMC-MYS-01", 1850, 2550, 2220),
                ("Potato", "APMC-BGM-01", 1950, 2600, 2300),

                ("Paddy", "APMC-MND-01", 2350, 2880, 2650),
                ("Paddy", "APMC-MYS-01", 2300, 2820, 2600),
                ("Paddy", "APMC-SMG-01", 2400, 2950, 2720),
                ("Paddy", "APMC-DVG-01", 2380, 2900, 2680),

                ("Ragi", "APMC-MYS-01", 3200, 3850, 3550),
                ("Ragi", "APMC-TMK-02", 3300, 3950, 3650),
                ("Ragi", "APMC-MND-01", 3150, 3780, 3500),
                ("Ragi", "APMC-BLR-01", 3350, 4050, 3720),
                ("Ragi", "APMC-HSN-01", 3250, 3800, 3580),

                ("Maize", "APMC-DVG-01", 1950, 2350, 2180),
                ("Maize", "APMC-BGM-01", 1900, 2300, 2120),
                ("Maize", "APMC-MYS-01", 1880, 2280, 2100),
                ("Maize", "APMC-SMG-01", 1920, 2320, 2150),

                ("Tur Dal", "APMC-DWD-01", 7200, 8450, 7950),
                ("Tur Dal", "APMC-BGM-01", 7100, 8300, 7800),
                ("Tur Dal", "APMC-BLR-01", 7400, 8650, 8150),
                ("Tur Dal", "APMC-MYS-01", 7050, 8200, 7700),

                ("Groundnut", "APMC-TMK-02", 5600, 6650, 6200),
                ("Groundnut", "APMC-DWD-01", 5750, 6800, 6350),
                ("Groundnut", "APMC-DVG-01", 5500, 6500, 6080),
                ("Groundnut", "APMC-MYS-01", 5450, 6400, 5950),

                ("Green Chilli", "APMC-KLR-01", 3200, 4600, 3950),
                ("Green Chilli", "APMC-BGM-01", 3100, 4450, 3850),
                ("Green Chilli", "APMC-BLR-01", 3400, 4800, 4150),
                ("Green Chilli", "APMC-MYS-01", 3000, 4300, 3700),

                ("Coconut", "APMC-TMK-01", 8800, 10800, 9850),
                ("Coconut", "APMC-HSN-02", 8600, 10500, 9600),
                ("Coconut", "APMC-MND-01", 8300, 9900, 9200),
                ("Coconut", "APMC-MYS-01", 8400, 10100, 9350),

                ("Cotton", "APMC-DWD-01", 6700, 7650, 7250),
                ("Cotton", "APMC-BGM-01", 6600, 7500, 7120),
                ("Cotton", "APMC-DVG-01", 6650, 7550, 7180),

                ("Turmeric", "APMC-MYS-02", 11200, 13800, 12600),
                ("Turmeric", "APMC-MYS-01", 11000, 13500, 12400),
                ("Turmeric", "APMC-BGM-01", 11400, 14100, 12850),

                ("Banana", "APMC-MYS-01", 1800, 2700, 2300),
                ("Banana", "APMC-MND-01", 1750, 2600, 2220),
                ("Banana", "APMC-BLR-01", 2050, 3000, 2580),
                ("Banana", "APMC-SMG-01", 1850, 2650, 2280),

                ("Jaggery", "APMC-MND-01", 3400, 4250, 3850),
                ("Jaggery", "APMC-BGM-01", 3500, 4350, 3950),
                ("Jaggery", "APMC-MYS-01", 3350, 4150, 3780),
            ]

            date_offsets = [
                (d_today, 1.00),
                (d_yest, 0.96),
                (d_3ago, 0.93),
                (d_7ago, 0.91),
            ]

            for idx, (crop_en, apmc_code, min_p, max_p, mod_p) in enumerate(base_prices):
                crop_id = crop_map[crop_en]
                apmc_id, district_id = apmc_map[apmc_code]
                for d_idx, (p_date, factor) in enumerate(date_offsets):
                    # Subtle deterministic variation across dates for realistic trend charts
                    adj = factor + (0.02 if (idx + d_idx) % 3 == 0 else -0.01 if d_idx > 0 else 0.0)
                    mn = round(min_p * adj, -1)
                    mx = round(max_p * adj, -1)
                    md = round(mod_p * adj, -1)
                    if md < mn:
                        md = mn
                    if md > mx:
                        md = mx
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO daily_crop_prices
                            (crop_id, district_id, apmc_id, min_price, max_price, modal_price, unit, price_date, source_id, source_label, is_sample_data)
                        VALUES (?, ?, ?, ?, ?, ?, 'Quintal', ?, ?, 'Demo Sample Dataset', 1)
                        """,
                        (crop_id, district_id, apmc_id, mn, mx, md, p_date, sample_source_id),
                    )

        # 7. Agricultural Information (all 9 required categories)
        agri_info_data = [
            ("Tomato", "cultivation", "ಬೆಳೆ ಸಾಗುವಳಿ",
             "ಟೊಮೇಟೊ ವೈಜ್ಞಾನಿಕ ಸಾಗುವಳಿ ವಿಧಾನ", "Tomato Scientific Cultivation Guide",
             "ನಾಟಿ ಮಾಡುವಿಕೆ, ಅಂತರ ಮತ್ತು ಮಲ್ಚಿಂಗ್ ಪದ್ಧತಿಗಳ ಸಂಪೂರ್ಣ ಮಾಹಿತಿ.",
             "1) ಬೀಜ ಪ್ರಮಾಣ: ಪ್ರತಿ ಎಕರೆಗೆ 100-150 ಗ್ರಾಂ ಉತ್ತಮ ತಳಿಯ ಬೀಜ ಬಳಸಿ.\n2) ಸಸಿಮಡಿ: 25-28 ದಿನಗಳ ಆರೋಗ್ಯಕರ ಸಸಿಗಳನ್ನು ನಾಟಿ ಮಾಡಿ.\n3) ಅಂತರ: ಸಾಲುಗಳ ನಡುವೆ 90 ಸೆಂ.ಮೀ ಮತ್ತು ಗಿಡಗಳ ನಡುವೆ 45-60 ಸೆಂ.ಮೀ ಅಂತರ ಕಾಪಾಡಿ.\n4) ಆಧಾರ: ಸಸ್ಯಗಳಿಗೆ ಕೋಲು ಅಥವಾ ದಾರದ ಆಧಾರ (Staking) ನೀಡುವುದರಿಂದ ಗುಣಮಟ್ಟದ ಹಣ್ಣು ಪಡೆಯಬಹುದು.",
             "tomato cultivation ಸಾಗುವಳಿ ನಾಟಿ ಟೊಮೇಟೊ ಬೆಳೆಯುವುದು ಹೇಗೆ", "ಮುಂಗಾರು ಮತ್ತು ಹಿಂಗಾರು (Kharif & Rabi)", "2026-12-01", "Karnataka Raitha Mitra Reference"),

            (None, "soil", "ಮಣ್ಣು ಸಿದ್ಧತೆ",
             "ಮಣ್ಣು ಪರೀಕ್ಷೆ ಮತ್ತು ಭೂಮಿ ಸಿದ್ಧತೆ ಮಾರ್ಗದರ್ಶಿ", "Soil Testing and Land Preparation",
             "ಬೆಳೆ ಬಿತ್ತನೆಗೆ ಮುನ್ನ ಮಣ್ಣಿನ ಫಲವತ್ತತೆ ಮತ್ತು pH ಮಟ್ಟ ಪರೀಕ್ಷಿಸುವ ವಿಧಾನ.",
             "1) ಹೊಲವನ್ನು 2-3 ಬಾರಿ ಆಳವಾಗಿ ಉಳುಮೆ ಮಾಡಿ ಮಣ್ಣನ್ನು ಹದಗೊಳಿಸಿ.\n2) ಪ್ರತಿ ಎಕರೆಗೆ 4-5 ಟನ್ ಚೆನ್ನಾಗಿ ಕೊಳೆತ ಕೊಟ್ಟಿಗೆ ಗೊಬ್ಬರ ಸೇರಿಸಿ.\n3) ಮಣ್ಣಿನ pH ಮಟ್ಟ 6.0 ರಿಂದ 7.5 ರ ನಡುವೆ ಇರುವುದು ಬಹುತೇಕ ಬೆಳೆಗಳಿಗೆ ಸೂಕ್ತವಾಗಿದೆ.\n4) ಪ್ರತಿ 2 ವರ್ಷಕ್ಕೊಮ್ಮೆ ಮಣ್ಣು ಪರೀಕ್ಷೆ ಮಾಡಿಸಿ ಶಿಫಾರಿತ ಪೋಷಕಾಂಶಗಳನ್ನು ಮಾತ್ರ ಬಳಸಿ.",
             "soil ಮಣ್ಣು ಉಳುಮೆ ಗೊಬ್ಬರ ಸಿದ್ಧತೆ ph", "ಎಲ್ಲಾ ಋತುಗಳು", "2026-12-01", "Soil Health Card Guidelines"),

            (None, "irrigation", "ನೀರಾವರಿ",
             "ಹನಿ ನೀರಾವರಿ ಮತ್ತು ನೀರು ನಿರ್ವಹಣೆ", "Drip Irrigation and Water Management",
             "ಕಡಿಮೆ ನೀರಿನಲ್ಲಿ ಹೆಚ್ಚು ಇಳುವರಿ ಪಡೆಯಲು ಹನಿ ನೀರಾವರಿ ಪದ್ಧತಿ.",
             "1) ಹನಿ ನೀರಾವರಿ ಪದ್ಧತಿಯಿಂದ 40% ರಿಂದ 60% ವರೆಗೆ ನೀರನ್ನು ಉಳಿಸಬಹುದು.\n2) ಹೂಬಿಡುವ ಮತ್ತು ಕಾಯಿ ಕಟ್ಟುವ ಹಂತದಲ್ಲಿ ನೀರಿನ ಕೊರತೆಯಾಗದಂತೆ ನೋಡಿಕೊಳ್ಳಿ.\n3) ಮಧ್ಯಾಹ್ನದ ಬಿಸಿಲಿನಲ್ಲಿ ನೀರು ಹಾಯಿಸುವುದಕ್ಕಿಂತ ಬೆಳಿಗ್ಗೆ ಅಥವಾ ಸಂಜೆ ನೀರು ಹಾಯಿಸುವುದು ಉತ್ತಮ.\n4) ಕೊಳವೆಬಾವಿ ಹಾಗೂ ಕೃಷಿ ಹೊಂಡದ ನೀರನ್ನು ಮಿತವಾಗಿ ಬಳಸಿ.",
             "irrigation ನೀರಾವರಿ ಹನಿ ನೀರು drip water", "ಬೇಸಿಗೆ ಮತ್ತು ಒಣಭೂಮಿ", "2026-12-01", "Krishi Bhagya Guidelines"),

            ("Paddy", "fertilizer", "ರಸಗೊಬ್ಬರಗಳು",
             "ಭತ್ತದ ಬೆಳೆಗೆ ಸಮತೋಲಿತ ರಸಗೊಬ್ಬರ ನಿರ್ವಹಣೆ", "Balanced Fertilizer Schedule for Paddy",
             "ಸಾರಜನಕ, ರಂಜಕ ಮತ್ತು ಪೊಟ್ಯಾಶ್ ಪ್ರಮಾಣ ಹಾಗೂ ಜೈವಿಕ ಗೊಬ್ಬರ ಬಳಕೆ.",
             "1) ನಾಟಿ ಸಮಯದಲ್ಲಿ ಸಂಪೂರ್ಣ ರಂಜಕ ಮತ್ತು ಅರ್ಧ ಭಾಗ ಸಾರಜನಕ ಹಾಗೂ ಪೊಟ್ಯಾಶ್ ನೀಡಿ.\n2) ನಾಟಿ ಮಾಡಿದ 25-30 ದಿನಗಳ ನಂತರ ಮತ್ತು 50-55 ದಿನಗಳ ನಂತರ ಉಳಿದ ಸಾರಜನಕವನ್ನು ಮೇಲುಗೊಬ್ಬರವಾಗಿ ನೀಡಿ.\n3) ಸತು (Zinc) ಕೊರತೆ ಕಂಡುಬಂದರೆ ಎಕರೆಗೆ 10 ಕಿ.ಗ್ರಾಂ ಜಿಂಕ್ ಸಲ್ಫೇಟ್ ಬಳಸಿ.\n4) ಹಸಿರೆಲೆ ಗೊಬ್ಬರ (ಡಯಾಂಚಾ/ಸೆಣಬು) ಬಳಕೆಯಿಂದ ಮಣ್ಣಿನ ಆರೋಗ್ಯ ವೃದ್ಧಿಸುತ್ತದೆ.",
             "fertilizer ಗೊಬ್ಬರ ರಸಗೊಬ್ಬರ ಭತ್ತ ಯೂರಿಯಾ npk", "ಮುಂಗಾರು (Kharif)", "2026-12-01", "UAS Bengaluru Package of Practices"),

            ("Tomato", "pest", "ಕೀಟ ನಿಯಂತ್ರಣ",
             "ಟೊಮೇಟೊ ಕಾಯಿ ಕೊರೆಯುವ ಹುಳು ಮತ್ತು ಬಿಳಿನೊಣ ನಿಯಂತ್ರಣ", "Tomato Fruit Borer & Whitefly Management",
             "ಸಮಗ್ರ ಕೀಟ ನಿರ್ವಹಣೆ (IPM) ಮೂಲಕ ರಾಸಾಯನಿಕ ವೆಚ್ಚ ಕಡಿಮೆ ಮಾಡುವ ವಿಧಾನ.",
             "1) ಪ್ರತಿ ಎಕರೆಗೆ 4-5 ಫೆರೋಮೋನ್ ಬಲೆಗಳನ್ನು (Pheromone Traps) ಅಳವಡಿಸಿ.\n2) ಬೇವಿನ ಎಣ್ಣೆ (Neem Oil 1500 ppm) ಪ್ರತಿ ಲೀಟರ್ ನೀರಿಗೆ 3 ಮಿ.ಲೀ ಬೆರೆಸಿ ಸಿಂಪಡಿಸಿ.\n3) ಹೊಲದ ಸುತ್ತಲೂ ಚೆಂಡು ಹೂವು (Marigold) ಬಲೆ ಬೆಳೆಯಾಗಿ ಬೆಳೆಯುವುದರಿಂದ ಕಾಯಿ ಕೊರೆಯುವ ಹುಳುವಿನ ಬಾಧೆ ಕಡಿಮೆಯಾಗುತ್ತದೆ.\n4) ತೀವ್ರ ಬಾಧೆ ಇದ್ದರೆ ಕೃಷಿ ಅಧಿಕಾರಿಗಳ ಸಲಹೆಯಂತೆ ಶಿಫಾರಿತ ಕೀಟನಾಶಕ ಬಳಸಿ.",
             "pest ಕೀಟ ಹುಳು ಬಿಳಿನೊಣ ನಿಯಂತ್ರಣ ಬೇವಿನ ಎಣ್ಣೆ", "ಎಲ್ಲಾ ಋತುಗಳು", "2026-12-01", "IIHR / UAS Pest Advisory"),

            ("Onion", "disease", "ರೋಗ ತಡೆಗಟ್ಟುವಿಕೆ",
             "ಈರುಳ್ಳಿ ನೇರಳೆ ಮಚ್ಚೆ ರೋಗ ಮತ್ತು ಕೊಳೆ ರೋಗ ತಡೆಗಟ್ಟುವಿಕೆ", "Onion Purple Blotch and Rot Prevention",
             "ಮಳೆಗಾಲದಲ್ಲಿ ಈರುಳ್ಳಿಗೆ ಬರುವ ಶಿಲೀಂಧ್ರ ರೋಗಗಳ ಮುನ್ನೆಚ್ಚರಿಕೆ ಕ್ರಮಗಳು.",
             "1) ಬಿತ್ತನೆಗೆ ಮುನ್ನ ಬೀಜವನ್ನು ಟ್ರೈಕೋಡರ್ಮಾ (Trichoderma) ನಿಂದ ಬೀಜೋಪಚಾರ ಮಾಡಿ.\n2) ಹೊಲದಲ್ಲಿ ನೀರು ನಿಲ್ಲದಂತೆ ಸೂಕ್ತ ಬಸಿಕಾಲುವೆ ವ್ಯವಸ್ಥೆ ಮಾಡಿ.\n3) ಎಲೆಗಳ ಮೇಲೆ ನೇರಳೆ ಬಣ್ಣದ ಮಚ್ಚೆಗಳು ಕಂಡುಬಂದರೆ ಶಿಫಾರಿತ ಶಿಲೀಂಧ್ರನಾಶಕವನ್ನು ಕೃಷಿ ತಜ್ಞರ ಸಲಹೆಯಂತೆ ಸಿಂಪಡಿಸಿ.\n4) ಪ್ರತಿ ವರ್ಷ ಒಂದೇ ಹೊಲದಲ್ಲಿ ಈರುಳ್ಳಿ ಬೆಳೆಯದೆ ಬೆಳೆ ಪರಿವರ್ತನೆ (Crop Rotation) ಅನುಸರಿಸಿ.",
             "disease ರೋಗ ನೇರಳೆ ಮಚ್ಚೆ ಕೊಳೆ ರೋಗ ಈರುಳ್ಳಿ", "ಮುಂಗಾರು (Kharif)", "2026-12-01", "Horticulture Department Reference"),

            ("Ragi", "harvest", "ಕೊಯ್ಲು",
             "ರಾಗಿ ಕೊಯ್ಲು ಮತ್ತು ಒಕ್ಕಣೆ ಪದ್ಧತಿ", "Ragi Harvesting and Threshing Best Practices",
             "ಸರಿಯಾದ ಸಮಯದಲ್ಲಿ ಕೊಯ್ಲು ಮಾಡಿ ಕಾಳು ನಷ್ಟ ತಪ್ಪಿಸುವ ವಿಧಾನ.",
             "1) ತೆನೆಗಳು 80-85% ಹಳದಿ ಮತ್ತು ಕಂದು ಬಣ್ಣಕ್ಕೆ ತಿರುಗಿದಾಗ ಕೊಯ್ಲು ಮಾಡುವುದು ಸೂಕ್ತ.\n2) ಕೊಯ್ಲು ಮಾಡಿದ ತೆನೆಗಳನ್ನು 3-4 ದಿನಗಳ ಕಾಲ ಬಿಸಿಲಿನಲ್ಲಿ ಚೆನ್ನಾಗಿ ಒಣಗಿಸಿ.\n3) ಧೂಳು ಮತ್ತು ಕಲ್ಲು ಸೇರದಂತೆ ಸ್ವಚ್ಛವಾದ ಕಣದಲ್ಲಿ ಅಥವಾ ಒಕ್ಕಣೆ ಯಂತ್ರದಿಂದ ಒಕ್ಕಣೆ ಮಾಡಿ.\n4) ಕಾಳಿನಲ್ಲಿ ತೇವಾಂಶ 10-12% ಕ್ಕಿಂತ ಕಡಿಮೆ ಇರುವಂತೆ ಒಣಗಿಸಿ.",
             "harvest ಕೊಯ್ಲು ಒಕ್ಕಣೆ ರಾಗಿ", "ಮುಂಗಾರು (Kharif)", "2026-12-01", "UAS Bengaluru Package of Practices"),

            ("Onion", "storage", "ಸಂಗ್ರಹಣೆ",
             "ಈರುಳ್ಳಿ ಮತ್ತು ಧಾನ್ಯಗಳ ವೈಜ್ಞಾನಿಕ ಸಂಗ್ರಹಣೆ", "Scientific Storage of Onion and Grains",
             "ಬೆಲೆ ಕುಸಿತದ ಸಮಯದಲ್ಲಿ ಉತ್ಪನ್ನವನ್ನು ಸುರಕ್ಷಿತವಾಗಿ ಸಂಗ್ರಹಿಸುವ ವಿಧಾನ.",
             "1) ಈರುಳ್ಳಿಯನ್ನು ಕತ್ತರಿಸಿದ ನಂತರ 10-15 ದಿನಗಳ ಕಾಲ ನೆರಳಿನಲ್ಲಿ ಚೆನ್ನಾಗಿ ಕ್ಯೂರಿಂಗ್ (Curing) ಮಾಡಿ.\n2) ಗಾಳಿಯಾಡುವ ಬಿದಿರು ಅಥವಾ ಜಾಲರಿ ಸಂಗ್ರಹಣಾ ಘಟಕಗಳಲ್ಲಿ ಸಂಗ್ರಹಿಸಿ.\n3) ಕೊಳೆತ ಅಥವಾ ಗಾಯಗೊಂಡ ಗಡ್ಡೆಗಳನ್ನು ಮೊದಲೇ ಬೇರ್ಪಡಿಸಿ.\n4) ಧಾನ್ಯಗಳನ್ನು ಹತ್ತಿರದ ಕರ್ನಾಟಕ ರಾಜ್ಯ ಉಗ್ರಾಣ ನಿಗಮದ (KSWC) ಗೋದಾಮುಗಳಲ್ಲಿ ಇರಿಸಿ ಒತ್ತೆ ಸಾಲ (Pledge Loan) ಸೌಲಭ್ಯ ಪಡೆಯಬಹುದು.",
             "storage ಸಂಗ್ರಹಣೆ ಗೋದಾಮು ಈರುಳ್ಳಿ ಧಾನ್ಯ", "ಕೊಯ್ಲಿನ ನಂತರ", "2026-12-01", "Agricultural Marketing Dept"),

            (None, "market_practices", "ಮಾರುಕಟ್ಟೆ ಪದ್ಧತಿಗಳು",
             "ಎಪಿಎಂಸಿ (APMC) ಮಾರಾಟ ಮತ್ತು ಗ್ರೇಡಿಂಗ್ ಮಾರ್ಗದರ್ಶಿ", "APMC Selling and Grading Best Practices",
             "ಉತ್ತಮ ದರ ಪಡೆಯಲು ವರ್ಗೀಕರಣ, ತೂಕ ಪರಿಶೀಲನೆ ಮತ್ತು ಆನ್‌ಲೈನ್ ಬಿಲ್ಲಿಂಗ್.",
             "1) ಬೆಳೆಯನ್ನು ಗಾತ್ರ ಮತ್ತು ಗುಣಮಟ್ಟದ ಆಧಾರದ ಮೇಲೆ ವರ್ಗೀಕರಿಸಿ (Grading) ಮಾರುಕಟ್ಟೆಗೆ ತಂದರೆ 10-20% ಹೆಚ್ಚು ಬೆಲೆ ಸಿಗುವ ಸಾಧ್ಯತೆ ಇರುತ್ತದೆ.\n2) ಎಪಿಎಂಸಿ ಯಾರ್ಡ್‌ನಲ್ಲಿ ಎಲೆಕ್ಟ್ರಾನಿಕ್ ತೂಕದ ಯಂತ್ರದಲ್ಲಿಯೇ ತೂಕ ಮಾಡಿಸಿ.\n3) ಮಾರಾಟದ ನಂತರ ಅಧಿಕೃತ ತಖ್ತೆ (Sale Slip / E-Permit) ಪಡೆಯಿರಿ.\n4) ಹಣವನ್ನು ನೇರವಾಗಿ ಬ್ಯಾಂಕ್ ಖಾತೆಗೆ (DBT/NEFT) ಪಡೆಯಲು ReMS/e-NAM ಪ್ಲಾಟ್‌ಫಾರ್ಮ್ ಬಳಸಿ.",
             "market ಮಾರುಕಟ್ಟೆ ಎಪಿಎಂಸಿ ಮಾರಾಟ ಗ್ರೇಡಿಂಗ್ ತೂಕ ಬೆಲೆ", "ವರ್ಷಪೂರ್ತಿ", "2026-12-01", "Karnataka APMC / ReMS Info"),
        ]
        for crop_en, cat, cat_kn, t_kn, t_en, sum_kn, cont_kn, kw, season, ver_date, src in agri_info_data:
            cid = crop_map.get(crop_en) if crop_en else None
            existing = conn.execute("SELECT id FROM agricultural_info WHERE title_en = ?", (t_en,)).fetchone()
            if not existing:
                conn.execute(
                    """
                    INSERT INTO agricultural_info
                        (crop_id, category, category_kn, title_kn, title_en, summary_kn, content_kn, keywords, season_kn, last_verified_date, source_name)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (cid, cat, cat_kn, t_kn, t_en, sum_kn, cont_kn, kw, season, ver_date, src),
                )

        # 8. Agricultural FAQs
        faqs_data = [
            (None, "market", "ಎಪಿಎಂಸಿಯಲ್ಲಿ ಬೆಳೆ ಮಾರಾಟ ಮಾಡಲು ಯಾವ ದಾಖಲೆಗಳು ಬೇಕು?",
             "What documents are needed to sell crops in APMC?",
             "ಎಪಿಎಂಸಿ ಯಾರ್ಡ್‌ನಲ್ಲಿ ಮಾರಾಟ ಮಾಡಲು ರೈತರ ಆಧಾರ್ ಕಾರ್ಡ್, ಬ್ಯಾಂಕ್ ಪಾಸ್‌ಬುಕ್ ವಿವರಗಳು ಮತ್ತು ಪಹಣಿ (RTC) ಅಥವಾ ರೈತ ಗುರುತಿನ ಚೀಟಿ (FRUITS ID) ಇರುವುದು ಸೂಕ್ತ. ReMS / e-NAM ನೋಂದಣಿಗಾಗಿ ಒಮ್ಮೆ ಮಾರುಕಟ್ಟೆ ಕಚೇರಿಯಲ್ಲಿ ವಿವರಗಳನ್ನು ನೀಡಿದರೆ ಸಾಕು.",
             "apmc documents ದಾಖಲೆ ಮಾರಾಟ fruits rtc aadhaar", "2026-12-01", "Karnataka APMC Info"),
            (None, "market", "ಮೋಡಲ್ ಬೆಲೆ (Modal Price) ಎಂದರೇನು?",
             "What is Modal Price in APMC market?",
             "ಮೋಡಲ್ ಬೆಲೆ ಎಂದರೆ ಆ ದಿನ ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ಅತಿ ಹೆಚ್ಚು ಪ್ರಮಾಣದ ಬೆಳೆ ಮಾರಾಟವಾದ ಸಾಮಾನ್ಯ (ಸರಾಸರಿ ಪ್ರಮುಖ) ದರವಾಗಿದೆ. ಕನಿಷ್ಠ ಬೆಲೆ ಮತ್ತು ಗರಿಷ್ಠ ಬೆಲೆಗಳ ನಡುವೆ ಬಹುತೇಕ ರೈತರಿಗೆ ಸಿಗುವ ದರವನ್ನು ಇದು ಸೂಚಿಸುತ್ತದೆ.",
             "modal price ಮೋಡಲ್ ಬೆಲೆ ಕನಿಷ್ಠ ಗರಿಷ್ಠ ದರ ಎಂದರೇನು", "2026-12-01", "Agricultural Marketing Dept"),
            (None, "cultivation", "ಮಣ್ಣು ಪರೀಕ್ಷೆಯನ್ನು ಎಲ್ಲಿ ಮತ್ತು ಹೇಗೆ ಮಾಡಿಸಬಹುದು?",
             "Where and how can I get soil testing done?",
             "ನಿಮ್ಮ ಹತ್ತಿರದ ರೈತ ಸಂಪರ್ಕ ಕೇಂದ್ರ (RSK) ಅಥವಾ ಜಿಲ್ಲಾ ಕೃಷಿ ತರಬೇತಿ ಕೇಂದ್ರದ ಮಣ್ಣು ಪರೀಕ್ಷಾ ಪ್ರಯೋಗಾಲಯದಲ್ಲಿ ಮಣ್ಣು ಪರೀಕ್ಷೆ ಮಾಡಿಸಬಹುದು. ಹೊಲದ 6-8 ಸ್ಥಳಗಳಿಂದ 'V' ಆಕಾರದ ಗುಂಡಿ ತೆಗೆದು ಮಣ್ಣಿನ ಮಾದರಿ ಸಂಗ್ರಹಿಸಿ ನೀಡಬೇಕು.",
             "soil testing ಮಣ್ಣು ಪರೀಕ್ಷೆ rsk ರೈತ ಸಂಪರ್ಕ ಕೇಂದ್ರ", "2026-12-01", "Dept of Agriculture Karnataka"),
            ("Tomato", "pest", "ಟೊಮೇಟೊ ಎಲೆ ಸುರುಳಿ ರೋಗಕ್ಕೆ ಪ್ರಾಥಮಿಕ ಪರಿಹಾರವೇನು?",
             "What is the primary remedy for Tomato Leaf Curl Virus?",
             "ಎಲೆ ಸುರುಳಿ ರೋಗವು ಬಿಳಿನೊಣದಿಂದ ಹರಡುವ ವೈರಸ್ ರೋಗವಾಗಿದೆ. ರೋಗಪೀಡಿತ ಗಿಡಗಳನ್ನು ತಕ್ಷಣ ಕಿತ್ತು ನಾಶಪಡಿಸಿ, ಹಳದಿ ಅಂಟು ಬಲೆಗಳನ್ನು (Yellow Sticky Traps) ಎಕರೆಗೆ 8-10 ಅಳವಡಿಸಿ ಮತ್ತು ಬೇವಿನ ಎಣ್ಣೆ ಸಿಂಪಡಿಸಿ.",
             "tomato leaf curl ಎಲೆ ಸುರುಳಿ ಟೊಮೇಟೊ ರೋಗ ಬಿಳಿನೊಣ", "2026-12-01", "UAS / IIHR Reference"),
            (None, "schemes", "ರೈತರು FRUITS ID ನೋಂದಣಿ ಏಕೆ ಮಾಡಿಸಬೇಕು?",
             "Why should farmers register for FRUITS ID?",
             "ಕರ್ನಾಟಕ ಸರ್ಕಾರದ ಎಲ್ಲಾ ಕೃಷಿ ಯೋಜನೆಗಳು, ಬೆಳೆ ವಿಮೆ, ಬರ ಪರಿಹಾರ ಮತ್ತು ಎಂಎಸ್‌ಪಿ (MSP) ಖರೀದಿ ಸೌಲಭ್ಯಗಳನ್ನು ನೇರವಾಗಿ ಬ್ಯಾಂಕ್ ಖಾತೆಗೆ ಪಡೆಯಲು FRUITS (Farmer Registration and Unified Beneficiary Information System) ಗುರುತಿನ ಸಂಖ್ಯೆ ಕಡ್ಡಾಯವಾಗಿದೆ.",
             "fruits id ನೋಂದಣಿ ಯೋಜನೆ ಪರಿಹಾರ msp", "2026-12-01", "FRUITS Portal Karnataka"),
        ]
        for crop_en, cat, q_kn, q_en, a_kn, kw, ver_date, src in faqs_data:
            cid = crop_map.get(crop_en) if crop_en else None
            existing = conn.execute("SELECT id FROM agricultural_faqs WHERE question_kn = ?", (q_kn,)).fetchone()
            if not existing:
                conn.execute(
                    """
                    INSERT INTO agricultural_faqs
                        (crop_id, category, question_kn, question_en, answer_kn, keywords, last_verified_date, source_name)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (cid, cat, q_kn, q_en, a_kn, kw, ver_date, src),
                )

        # 9. Government Schemes (with explicit official URLs & last verified date)
        schemes_data = [
            ("ಪ್ರಧಾನ ಮಂತ್ರಿ ಕಿಸಾನ್ ಸಮ್ಮಾನ್ ನಿಧಿ (PM-KISAN)", "PM-KISAN Samman Nidhi", "income_support",
             "ಸಣ್ಣ ಮತ್ತು ಅತಿ ಸಣ್ಣ ಸೇರಿದಂತೆ ಅರ್ಹ ಭೂಮಾಲೀಕ ರೈತ ಕುಟುಂಬಗಳಿಗೆ ಆರ್ಥಿಕ ನೆರವು ನೀಡುವ ಕೇಂದ್ರ ಸರ್ಕಾರದ ಯೋಜನೆ.",
             "ಕೃಷಿ ಭೂಮಿ ಹೊಂದಿರುವ ಅರ್ಹ ರೈತ ಕುಟುಂಬಗಳು (e-KYC ಮತ್ತು ಬ್ಯಾಂಕ್ ಖಾತೆ ಆಧಾರ್ ಲಿಂಕ್ ಕಡ್ಡಾಯ).",
             "ವಾರ್ಷಿಕ ₹6,000 ಆರ್ಥಿಕ ನೆರವು, ತಲಾ ₹2,000 ರಂತೆ 3 ಸಮಾನ ಕಂತುಗಳಲ್ಲಿ ನೇರವಾಗಿ ಬ್ಯಾಂಕ್ ಖಾತೆಗೆ (DBT).",
             "ಆಧಾರ್ ಕಾರ್ಡ್, ಭೂ ದಾಖಲೆ (ಪಹಣಿ/RTC), ಬ್ಯಾಂಕ್ ಪಾಸ್‌ಬುಕ್, ಮೊಬೈಲ್ ಸಂಖ್ಯೆ.",
             "ಹತ್ತಿರದ CSC ಕೇಂದ್ರ, ರೈತ ಸಂಪರ್ಕ ಕೇಂದ್ರ ಅಥವಾ pmkisan.gov.in ಪೋರ್ಟಲ್ ಮೂಲಕ ಅರ್ಜಿ ಮತ್ತು e-KYC ಪೂರ್ಣಗೊಳಿಸಬಹುದು.",
             "https://pmkisan.gov.in/", "2026-12-01"),

            ("ಕರ್ನಾಟಕ ರೈತ ಸುರಕ್ಷಾ ಪ್ರಧಾನ ಮಂತ್ರಿ ಫಸಲ್ ಬೀಮಾ ಯೋಜನೆ (PMFBY)", "PMFBY Crop Insurance", "insurance",
             "ಪ್ರಕೃತಿ ವಿಕೋಪ, ಅನಾವೃಷ್ಟಿ, ಅತಿವೃಷ್ಟಿ ಅಥವಾ ಕೀಟ ಬಾಧೆಯಿಂದ ಬೆಳೆ ನಷ್ಟವಾದಾಗ ರೈತರಿಗೆ ವಿಮಾ ರಕ್ಷಣೆ ನೀಡುವ ಯೋಜನೆ.",
             "ಅಧಿಸೂಚಿತ ಬೆಳೆಗಳನ್ನು ಬೆಳೆಯುವ ಸಾಲ ಪಡೆದ ಹಾಗೂ ಸಾಲ ಪಡೆಯದ ಎಲ್ಲಾ ರೈತರು ಮತ್ತು ಗೇಣಿದಾರರು.",
             "ಬೆಳೆ ನಷ್ಟದ ಸಂದರ್ಭದಲ್ಲಿ ವಿಮಾ ಮೊತ್ತಕ್ಕೆ ಅನುಗುಣವಾಗಿ ಆರ್ಥಿಕ ಪರಿಹಾರ (ಮುಂಗಾರು ಬೆಳೆಗಳಿಗೆ 2%, ಹಿಂಗಾರು 1.5%, ವಾಣಿಜ್ಯ ಬೆಳೆಗಳಿಗೆ 5% ರೈತ ಪ್ರೀಮಿಯಂ).",
             "FRUITS ID, ಆಧಾರ್ ಕಾರ್ಡ್, ಪಹಣಿ (RTC), ಬ್ಯಾಂಕ್ ಖಾತೆ ವಿವರ, ಬಿತ್ತನೆ ದೃಢೀಕರಣ ಪತ್ರ.",
             "ಸಂರಕ್ಷಣೆ (Samrakshane) ಪೋರ್ಟಲ್, ಬ್ಯಾಂಕ್ ಶಾಖೆ ಅಥವಾ ಗ್ರಾಮ ಒನ್ / CSC ಕೇಂದ್ರಗಳಲ್ಲಿ ಕೊನೆಯ ದಿನಾಂಕದೊಳಗೆ ನೋಂದಾಯಿಸಿ.",
             "https://samrakshane.karnataka.gov.in/", "2026-12-01"),

            ("ರೈತ ಸಿರಿ ಯೋಜನೆ (ಸಿರಿಧಾನ್ಯ ಪ್ರೋತ್ಸಾಹ)", "Raitha Siri Millet Incentive", "subsidy",
             "ರಾಗಿ, ನವಣೆ, ಸಾಮೆ, ಹಾರಕ, ಕೊರಲೆ ಮುಂತಾದ ಸಿರಿಧಾನ್ಯ ಬೆಳೆಗಳ ಸಾಗುವಳಿಯನ್ನು ಉತ್ತೇಜಿಸುವ ಕರ್ನಾಟಕ ಸರ್ಕಾರದ ಯೋಜನೆ.",
             "ಕರ್ನಾಟಕದಲ್ಲಿ ಅಧಿಸೂಚಿತ ಸಿರಿಧಾನ್ಯ ಬೆಳೆಗಳನ್ನು ಬೆಳೆಯುವ ರೈತರು (FRUITS ಪೋರ್ಟಲ್‌ನಲ್ಲಿ ನೋಂದಾಯಿತರಾಗಿರಬೇಕು).",
             "ಪ್ರತಿ ಹೆಕ್ಟೇರ್‌ಗೆ ನಗದು ಪ್ರೋತ್ಸಾಹ ಧನ (ಸರ್ಕಾರದ ಚಾಲ್ತಿ ಮಾರ್ಗಸೂಚಿಗಳ ಪ್ರಕಾರ ನೇರ ಬ್ಯಾಂಕ್ ವರ್ಗಾವಣೆ).",
             "FRUITS ID, ಆಧಾರ್ ಕಾರ್ಡ್, ಪಹಣಿ (RTC), ಬೆಳೆ ಸಮೀಕ್ಷೆ ವಿವರ, ಬ್ಯಾಂಕ್ ಖಾತೆ.",
             "ರೈತ ಸಂಪರ್ಕ ಕೇಂದ್ರ (RSK) ಸಂಪರ್ಕಿಸಿ ಅಥವಾ ಬೆಳೆ ಸಮೀಕ್ಷೆಯಲ್ಲಿ ಸಿರಿಧಾನ್ಯ ಬೆಳೆಯನ್ನು ದಾಖಲಿಸಿ.",
             "https://raitamitra.karnataka.gov.in/", "2026-12-01"),

            ("ಕೃಷಿ ಭಾಗ್ಯ ಯೋಜನೆ", "Krishi Bhagya Scheme", "irrigation",
             "ಮಳೆ ಆಧಾರಿತ ಕೃಷಿ ಭೂಮಿಯಲ್ಲಿ ಮಳೆ ನೀರು ಕೊಯ್ಲು, ಕೃಷಿ ಹೊಂಡ, ಪಾಲಿಥೀನ್ ಹೊದಿಕೆ ಮತ್ತು ಸೂಕ್ಷ್ಮ ನೀರಾವರಿಗೆ ಸಹಾಯಧನ ನೀಡುವ ಯೋಜನೆ.",
             "ಮಳೆ ಆಧಾರಿತ ಕೃಷಿ ಪ್ರದೇಶದ ಅರ್ಹ ರೈತರು (ಸಣ್ಣ, ಅತಿ ಸಣ್ಣ ಮತ್ತು ಇತರ ರೈತರಿಗೆ ಸರ್ಕಾರಿ ನಿಯಮದಂತೆ ಆದ್ಯತೆ).",
             "ಕೃಷಿ ಹೊಂಡ ನಿರ್ಮಾಣ, ಡೀಸೆಲ್/ಸೋಲಾರ್ ಪಂಪ್‌ಸೆಟ್ ಮತ್ತು ತುಂತುರು/ಹನಿ ನೀರಾವರಿ ಘಟಕಗಳಿಗೆ ಸಹಾಯಧನ.",
             "FRUITS ID, ಆಧಾರ್ ಕಾರ್ಡ್, ಜಮೀನು ದಾಖಲೆಗಳು (RTC), ಬ್ಯಾಂಕ್ ಪಾಸ್‌ಬುಕ್, ಜಾತಿ ಪ್ರಮಾಣ ಪತ್ರ (ಅನ್ವಯವಾದರೆ).",
             "ಹತ್ತಿರದ ರೈತ ಸಂಪರ್ಕ ಕೇಂದ್ರ (RSK) ದಲ್ಲಿ ಅರ್ಜಿ ಸಲ್ಲಿಸಿ.",
             "https://raitamitra.karnataka.gov.in/", "2026-12-01"),

            ("ಕಿಸಾನ್ ಕ್ರೆಡಿಟ್ ಕಾರ್ಡ್ (KCC)", "Kisan Credit Card (KCC)", "credit",
             "ಬೀಜ, ಗೊಬ್ಬರ, ಕೀಟನಾಶಕ ಮತ್ತು ಕೃಷಿ ಚಟುವಟಿಕೆಗಳಿಗೆ ಕಡಿಮೆ ಬಡ್ಡಿ ದರದಲ್ಲಿ ಅಲ್ಪಾವಧಿ ಬೆಳೆ ಸಾಲ ಒದಗಿಸುವ ಯೋಜನೆ.",
             "ವೈಯಕ್ತಿಕ ಅಥವಾ ಜಂಟಿ ಕೃಷಿಕರು, ಗೇಣಿದಾರರು, ಪಶುಸಂಗೋಪನೆ ಮತ್ತು ಮೀನುಗಾರಿಕೆ ರೈತರು.",
             "ಕಡಿಮೆ ಬಡ್ಡಿ ದರದಲ್ಲಿ ಬೆಳೆ ಸಾಲ ಮತ್ತು ಸಮಯಕ್ಕೆ ಸರಿಯಾಗಿ ಮರುಪಾವತಿ ಮಾಡಿದರೆ ಬಡ್ಡಿ ರಿಯಾಯಿತಿ ಸೌಲಭ್ಯ.",
             "ಆಧಾರ್ ಕಾರ್ಡ್, ಪ್ಯಾನ್/ಗುರುತಿನ ಚೀಟಿ, ಭೂ ದಾಖಲೆ (RTC), ಪಾಸ್‌ಪೋರ್ಟ್ ಅಳತೆಯ ಫೋಟೋ.",
             "ಹತ್ತಿರದ ರಾಷ್ಟ್ರೀಕೃತ ಬ್ಯಾಂಕ್, ಸಹಕಾರಿ ಸಂಘ (PACS) ಅಥವಾ ಗ್ರಾಮೀಣ ಬ್ಯಾಂಕ್‌ನಲ್ಲಿ ಅರ್ಜಿ ಸಲ್ಲಿಸಿ.",
             "https://www.myscheme.gov.in/schemes/kcc", "2026-12-01"),

            ("ಮಣ್ಣಿನ ಆರೋಗ್ಯ ಕಾರ್ಡ್ ಯೋಜನೆ", "Soil Health Card Scheme", "soil_health",
             "ಪ್ರತಿ ರೈತರ ಹೊಲದ ಮಣ್ಣಿನ ಪೋಷಕಾಂಶ ಸ್ಥಿತಿಯನ್ನು ಪರೀಕ್ಷಿಸಿ ಬೆಳೆವಾರು ಗೊಬ್ಬರ ಶಿಫಾರಸು ನೀಡುವ ಯೋಜನೆ.",
             "ದೇಶದ ಎಲ್ಲಾ ಕೃಷಿ ಭೂಮಿ ಹೊಂದಿರುವ ರೈತರು.",
             "ಉಚಿತ ಅಥವಾ ಸಬ್ಸಿಡಿ ದರದಲ್ಲಿ ಮಣ್ಣು ಪರೀಕ್ಷೆ ಮತ್ತು ರಸಗೊಬ್ಬರ ವೆಚ್ಚ ಕಡಿಮೆ ಮಾಡಲು ವೈಜ್ಞಾನಿಕ ಶಿಫಾರಸು ಪತ್ರ.",
             "ರೈತರ ಹೆಸರು, ಮೊಬೈಲ್ ಸಂಖ್ಯೆ, ಜಮೀನು ಸರ್ವೆ ನಂಬರ್ ಮತ್ತು ಮಣ್ಣಿನ ಮಾದರಿ.",
             "ಹತ್ತಿರದ ರೈತ ಸಂಪರ್ಕ ಕೇಂದ್ರ (RSK) ಅಥವಾ ಕೃಷಿ ವಿಜ್ಞಾನ ಕೇಂದ್ರ (KVK) ದಲ್ಲಿ ಮಣ್ಣಿನ ಮಾದರಿ ಸಲ್ಲಿಸಿ.",
             "https://soilhealth.dac.gov.in/", "2026-12-01"),
        ]
        for n_kn, n_en, cat, desc, elig, ben, docs, proc, url, ver_date in schemes_data:
            conn.execute(
                """
                INSERT OR IGNORE INTO government_schemes
                    (name_kn, name_en, category, description_kn, eligibility_kn, benefits_kn, required_documents_kn, application_procedure_kn, official_source_url, last_verified_date)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (n_kn, n_en, cat, desc, elig, ben, docs, proc, url, ver_date),
            )

        # 10. Government Policies
        policies_data = [
            ("ಕನಿಷ್ಠ ಬೆಂಬಲ ಬೆಲೆ (MSP) ಮತ್ತು ಖರೀದಿ ನೀತಿ", "Minimum Support Price (MSP) Procurement Policy",
             "ಕೃಷಿ ಮತ್ತು ಸಹಕಾರ ಇಲಾಖೆ / NAFED",
             "ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ಬೆಲೆ ಕುಸಿದಾಗ ರೈತರನ್ನು ರಕ್ಷಿಸಲು ಭತ್ತ, ರಾಗಿ, ಜೋಳ, ತೊಗರಿ, ಕಡಲೆಕಾಯಿ ಮುಂತಾದ ಬೆಳೆಗಳಿಗೆ ಸರ್ಕಾರ ನಿಗದಿಪಡಿಸುವ ಬೆಂಬಲ ಬೆಲೆ ವ್ಯವಸ್ಥೆ.",
             "• ಪ್ರತಿ ಹಂಗಾಮಿಗೆ ಮುನ್ನ ಕೇಂದ್ರ ಸರ್ಕಾರ MSP ದರ ಪ್ರಕಟಿಸುತ್ತದೆ.\n• ಕರ್ನಾಟಕದಲ್ಲಿ FRUITS ID ಮೂಲಕ ರೈತರು ಖರೀದಿ ಕೇಂದ್ರಗಳಲ್ಲಿ ನೋಂದಾಯಿಸಬಹುದು.\n• ಗುಣಮಟ್ಟದ (FAQ) ಮಾನದಂಡದ ಪ್ರಕಾರ ಉತ್ಪನ್ನ ಖರೀದಿಸಿ ನೇರ ಬ್ಯಾಂಕ್ ಖಾತೆಗೆ ಹಣ ಜಮೆ ಮಾಡಲಾಗುತ್ತದೆ.",
             "https://dfpd.gov.in/", "2026-12-01"),
            ("ಕರ್ನಾಟಕ ಏಕೀಕೃತ ಕೃಷಿ ಮಾರುಕಟ್ಟೆ ವೇದಿಕೆ (ReMS / UMP)", "Karnataka Unified Market Platform (ReMS)",
             "ಕೃಷಿ ಮಾರಾಟ ಇಲಾಖೆ, ಕರ್ನಾಟಕ ಸರ್ಕಾರ",
             "ರಾಜ್ಯದ ಎಪಿಎಂಸಿ ಮಾರುಕಟ್ಟೆಗಳನ್ನು ಆನ್‌ಲೈನ್ ಮೂಲಕ ಜೋಡಿಸಿ ಪಾರದರ್ಶಕ ಇ-ಹರಾಜು ಮತ್ತು ಡಿಜಿಟಲ್ ಪಾವತಿ ಒದಗಿಸುವ ನೀತಿ.",
             "• ರೈತರು ರಾಜ್ಯದ ಯಾವುದೇ ನೋಂದಾಯಿತ ಖರೀದಿದಾರರಿಂದ ಸ್ಪರ್ಧಾತ್ಮಕ ಬಿಡ್ ಪಡೆಯಬಹುದು.\n• ಇ-ತೂಕ ಮತ್ತು ಎಲೆಕ್ಟ್ರಾನಿಕ್ ಸೇಲ್ ಬಿಲ್ ವ್ಯವಸ್ಥೆ.\n• ಮಾರಾಟದ ಹಣವನ್ನು ನೇರವಾಗಿ ರೈತರ ಬ್ಯಾಂಕ್ ಖಾತೆಗೆ ವರ್ಗಾವಣೆ.",
             "https://www.remsl.in/", "2026-12-01"),
        ]
        for t_kn, t_en, dept, sum_kn, pts, url, ver_date in policies_data:
            conn.execute(
                """
                INSERT OR IGNORE INTO government_policies
                    (title_kn, title_en, department_kn, summary_kn, key_points_kn, official_source_url, last_verified_date)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (t_kn, t_en, dept, sum_kn, pts, url, ver_date),
            )

        # 11. Sample Farmer for quick testing/demo (can also register new farmers anytime)
        conn.execute(
            """
            INSERT OR IGNORE INTO farmers (name, mobile, district_id, accessibility_mode)
            VALUES (?, ?, ?, 0)
            """,
            ("ರಮೇಶ್ ಗೌಡ", "9876543210", district_map["Mysuru"]),
        )

    bump_cache_version()
