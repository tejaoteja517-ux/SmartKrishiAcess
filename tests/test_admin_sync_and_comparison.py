"""Tests for admin CRUD, instant assistant synchronization, CSV import, alerts, and APMC comparison."""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from admin.services import import_prices_from_csv
from services.comparison_service import compare_crop_across_apmcs


def test_admin_price_update_syncs_immediately_to_assistant_and_alerts(client: TestClient):
    today = date.today().isoformat()

    # 1. Farmer creates a price alert for Tomato in Mysuru at target ₹2600
    client.post("/login", data={"name": "ರಮೇಶ್", "mobile": "9876543210", "district_id": 1})
    alert_resp = client.post(
        "/alerts",
        data={"crop_id": 1, "district_id": 1, "apmc_id": 1, "target_modal_price": 2600},
        follow_redirects=False,
    )
    assert alert_resp.status_code == 303

    # 2. Admin logs in and updates Tomato price in Bandipalya APMC Mysuru (apmc_id=1) to 2750
    client.post("/admin/login", data={"username": "admin", "password": "KrishiAdmin@2026"})
    up = client.post(
        "/admin/prices/upsert",
        data={
            "crop_id": 1,
            "apmc_id": 1,
            "min_price": 2200,
            "max_price": 3100,
            "modal_price": 2750,
            "unit": "Quintal",
            "price_date": today,
            "source_label": "Admin Verified Update",
            "note": "Demo live sync test",
        },
        follow_redirects=False,
    )
    assert up.status_code == 303
    assert "synchronized" in up.headers["location"]

    # 3. Farmer assistant IMMEDIATELY retrieves ₹2,750 without restart
    ask_resp = client.post("/api/assistant/ask", json={"query": "ಇವತ್ತು ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?"})
    assert ask_resp.status_code == 200
    ans = ask_resp.json()["answer_kn"]
    assert "2,750" in ans

    # 4. Farmer alerts page shows triggered notification
    alerts_page = client.get("/alerts")
    assert alerts_page.status_code == 200
    assert "2,750" in alerts_page.text

    # 5. Admin update history records the change
    hist_page = client.get("/admin/history")
    assert hist_page.status_code == 200
    assert "Demo live sync test" in hist_page.text


def test_admin_new_crop_and_alias_syncs_with_assistant(client: TestClient):
    client.post("/admin/login", data={"username": "admin", "password": "KrishiAdmin@2026"})
    client.post(
        "/admin/crops",
        data={
            "name_en": "Ginger",
            "name_kn": "ಶುಂಠಿ",
            "category_en": "Spices",
            "category_kn": "ಮಸಾಲೆ",
            "default_unit": "Quintal",
            "description_kn": "ಹಾಸನ ಮತ್ತು ಶಿವಮೊಗ್ಗದಲ್ಲಿ ಬೆಳೆಯುವ ಮಸಾಲೆ ಬೆಳೆ.",
        },
    )
    client.post("/login", data={"name": "ರಮೇಶ್", "mobile": "9876543210", "district_id": 1})
    res = client.post("/api/assistant/ask", json={"query": "ಶುಂಠಿ ಬೆಲೆ ಎಷ್ಟು?"}).json()
    assert res["entities"]["crop"] == "ಶುಂಠಿ"


def test_csv_import_and_apmc_comparison(isolated_db):
    today = date.today().isoformat()
    csv_payload = (
        "crop_name,apmc_code,min_price,max_price,modal_price,unit,price_date,source_label\n"
        f"Tomato,APMC-MYS-01,2000,2900,2650,Quintal,{today},CSV Test\n"
        f"InvalidCrop,APMC-MYS-01,100,200,150,Quintal,{today},CSV Test\n"
    )
    result = import_prices_from_csv(csv_payload, admin_id=1)
    assert result["imported"] == 1
    assert len(result["errors"]) == 1

    comp = compare_crop_across_apmcs(crop_id=1)
    assert comp["summary"]["market_count"] >= 5
    assert comp["summary"]["highest"]["modal_price"] >= comp["summary"]["lowest"]["modal_price"]
    assert "ಸಾಗಾಣಿಕೆ" in comp["disclaimer_kn"]


def test_csv_import_accepts_alternative_headers_and_market_names(isolated_db):
    today = date.today().isoformat()
    csv_payload = (
        "Crop Name,District,APMC,Minimum Price,Maximum Price,Modal Price,Date\n"
        f"Tomato,Mysuru,Bandipalya APMC,2100,2900,2500,{today}\n"
    )
    result = import_prices_from_csv(csv_payload, admin_id=1)
    assert result["imported"] == 1
    assert result["errors"] == []
