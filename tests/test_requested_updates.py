"""Regression and acceptance tests for the requested Smart Krishi Access updates."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi.testclient import TestClient

from assistant.assistant_service import process_farmer_query
from assistant.date_utils import kolkata_today


def test_named_kannada_relative_ranges(isolated_db):
    for question in (
        "ಕಳೆದ ಏಳು ದಿನಗಳ ಟೊಮೇಟೊ ಬೆಲೆ ತಿಳಿಸು",
        "ಕಳೆದ 7 ದಿನಗಳ ಟೊಮೇಟೊ ಬೆಲೆ ತಿಳಿಸು",
        "ಕಳೆದ ವಾರ ಟೊಮೇಟೊ ಬೆಲೆ",
        "ಕಳೆದ ತಿಂಗಳು ಟೊಮೇಟೊ ಬೆಲೆ",
    ):
        res = process_farmer_query(
            question,
            session_key=f"range-{hash(question)}",
            farmer_id=1,
            farmer_default_district_id=1,
        )
        assert ":" in res["entities"]["target_date"]

    today = kolkata_today().isoformat()
    assert today


def test_today_yesterday_temporal_comparison(isolated_db):
    res = process_farmer_query(
        "ಇವತ್ತು ಮತ್ತು ನಿನ್ನೆ ಟೊಮೇಟೊ ಬೆಲೆ ಹೋಲಿಕೆ ಮಾಡು",
        session_key="today-yesterday-comparison",
        farmer_id=1,
        farmer_default_district_id=1,
    )
    assert res["intent"] == "compare_crop_prices"
    assert "ದಿನಾಂಕದ ಬೆಲೆ ಹೋಲಿಕೆ" in res["answer_kn"]


def test_last_two_days_and_exact_date_filtering(isolated_db):
    today = date.today()
    today_str = today.isoformat()
    yest_str = (today - timedelta(days=1)).isoformat()
    three_days_ago = (today - timedelta(days=3)).isoformat()
    seven_days_ago = (today - timedelta(days=7)).isoformat()

    # 1. No date mentioned -> last 2 days ONLY (today and yesterday), never older dates
    r_auto = process_farmer_query("ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?", session_key="u-auto", farmer_id=1, farmer_default_district_id=1)
    assert today_str in r_auto["answer_kn"]
    assert yest_str in r_auto["answer_kn"]
    assert three_days_ago not in r_auto["answer_kn"]
    assert seven_days_ago not in r_auto["answer_kn"]

    # 2. Today mentioned -> only today's date
    r_today = process_farmer_query("ಇವತ್ತು ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?", session_key="u-today", farmer_id=1, farmer_default_district_id=1)
    assert today_str in r_today["answer_kn"]
    assert yest_str not in r_today["answer_kn"]

    # 3. Yesterday mentioned -> only yesterday's date
    r_yest = process_farmer_query("ನಿನ್ನೆ ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟಿತ್ತು?", session_key="u-yest", farmer_id=1, farmer_default_district_id=1)
    assert yest_str in r_yest["answer_kn"]
    assert today_str not in r_yest["answer_kn"]

    # 4. Particular date mentioned -> only that requested date
    r_exact = process_farmer_query(f"{three_days_ago} ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?", session_key="u-exact", farmer_id=1, farmer_default_district_id=1)
    assert three_days_ago in r_exact["answer_kn"]
    assert today_str not in r_exact["answer_kn"]


def test_crop_price_without_apmc_displays_highest_and_lowest_apmc(isolated_db):
    r = process_farmer_query("ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?", session_key="u-hilo", farmer_id=1, farmer_default_district_id=1)
    ans = r["answer_kn"]
    assert "ಅತಿ ಹೆಚ್ಚಿನ ಬೆಲೆ" in ans
    assert "ಅತಿ ಕಡಿಮೆ ಬೆಲೆ" in ans
    assert "ಕೋಲಾರ" in ans  # Highest tomato APMC in seed data


def test_source_display_agmarknet_vs_admin_updated_and_ui_updates(client: TestClient):
    today_str = date.today().isoformat()
    client.post("/login", data={"name": "ರಮೇಶ್", "mobile": "9876543210", "district_id": 1})

    # Footer simplified on landing & farmer pages, no technical descriptions
    landing = client.get("/")
    assert landing.status_code == 200
    assert "Smart Krishi Access" in landing.text
    assert "ಸ್ಮಾರ್ಟ್ ಕೃಷಿ ಆಕ್ಸೆಸ್" in landing.text
    assert "Local SQLite Database" not in landing.text
    assert "Demo Sample Dataset" not in landing.text

    # Dashboard shows Agmarknet, never Demo Sample Dataset
    dash = client.get("/dashboard")
    assert dash.status_code == 200
    assert "Agmarknet" in dash.text
    assert "Demo Sample Dataset" not in dash.text

    # Compare page shows Agmarknet, never Demo Sample Dataset
    cmp_page = client.get("/compare")
    assert cmp_page.status_code == 200
    assert "Agmarknet" in cmp_page.text
    assert "Demo Sample Dataset" not in cmp_page.text

    # Assistant page removed STT/TTS engine info box below suggested questions
    asst_page = client.get("/assistant")
    assert asst_page.status_code == 200
    assert "Voice Engine Status (Honest Report)" not in asst_page.text
    assert "ಮಾದರಿ ಪ್ರಶ್ನೆಗಳು" in asst_page.text

    # Sample query displays Agmarknet, never Demo Sample Dataset
    q1 = client.post("/api/assistant/ask", json={"query": "ಇವತ್ತು ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?"}).json()
    assert "Agmarknet" in q1["answer_kn"]
    assert "Demo Sample Dataset" not in q1["answer_kn"]
    assert "Demo Dataset" not in q1["answer_kn"]

    # Admin updates price -> farmer assistant displays Admin Updated
    client.post("/admin/login", data={"username": "admin", "password": "KrishiAdmin@2026"})
    client.post(
        "/admin/prices/upsert",
        data={
            "crop_id": 1,
            "apmc_id": 1,
            "min_price": 2100,
            "max_price": 2900,
            "modal_price": 2500,
            "unit": "Quintal",
            "price_date": today_str,
            "source_label": "Admin Manual Entry",
        },
    )
    q2 = client.post("/api/assistant/ask", json={"query": "ಇವತ್ತು ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?"}).json()
    assert "Admin Updated" in q2["answer_kn"]
    assert "Demo Sample Dataset" not in q2["answer_kn"]


def test_admin_registration_with_env_secret_key(client: TestClient, monkeypatch):
    monkeypatch.setenv("ADMIN_REGISTRATION_SECRET", "MY_SUPER_ENV_SECRET_99")

    reg_page = client.get("/admin/register")
    assert reg_page.status_code == 200
    assert "Register as Admin" in reg_page.text

    # Wrong secret key rejected
    bad = client.post(
        "/admin/register",
        data={
            "full_name": "Suresh Rao",
            "mobile": "9876501234",
            "district_id": 1,
            "username": "suresh_apmc",
            "password": "Password123",
            "secret_key": "WRONG_KEY",
        },
    )
    assert bad.status_code == 400
    assert "Invalid secret key" in bad.text

    # Valid secret key registers and logs into admin dashboard
    ok = client.post(
        "/admin/register",
        data={
            "full_name": "Suresh Rao",
            "mobile": "9876501234",
            "district_id": 1,
            "username": "suresh_apmc",
            "password": "Password123",
            "secret_key": "MY_SUPER_ENV_SECRET_99",
        },
        follow_redirects=False,
    )
    assert ok.status_code == 303
    assert ok.headers["location"] == "/admin/dashboard"

    dash = client.get("/admin/dashboard")
    assert dash.status_code == 200
    assert "Admin Dashboard Summary" in dash.text
