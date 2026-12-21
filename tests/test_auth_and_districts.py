"""Login, session security, and strict district isolation tests."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_farmer_registration_login_and_district_isolation(client: TestClient):
    # Invalid mobile rejected
    bad_resp = client.post(
        "/login",
        data={"name": "ರವಿ", "mobile": "12345", "district_id": 1},
        follow_redirects=False,
    )
    assert bad_resp.status_code == 400

    # Valid registration/login for Mysuru (district_id=1)
    resp = client.post(
        "/login",
        data={"name": "ರವಿ ಕುಮಾರ್", "mobile": "9988776655", "district_id": 1},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"] == "/dashboard"

    dash = client.get("/dashboard")
    assert dash.status_code == 200
    assert "ಮೈಸೂರು" in dash.text
    # Ensure Hubballi / Belagavi prices are NOT mixed into Mysuru dashboard
    assert "ಹುಬ್ಬಳ್ಳಿ ಅಮರಗೋಳ" not in dash.text
    assert "ಬೆಳಗಾವಿ ಎಪಿಎಂಸಿ" not in dash.text

    # Switch district explicitly to Shivamogga (district_id=4)
    sw = client.post("/farmer/district", data={"district_id": 4, "next_url": "/dashboard"}, follow_redirects=True)
    assert sw.status_code == 200
    assert "ಶಿವಮೊಗ್ಗ" in sw.text
    assert "ಶಿವಮೊಗ್ಗ ಎಪಿಎಂಸಿ" in sw.text


def test_admin_auth_and_role_isolation(client: TestClient):
    # Farmer login first
    client.post("/login", data={"name": "ರವಿ", "mobile": "9876543211", "district_id": 1})

    # Farmer cannot access admin dashboard
    adm_blocked = client.get("/admin/dashboard", follow_redirects=False)
    assert adm_blocked.status_code == 303
    assert adm_blocked.headers["location"] == "/admin/login"

    # Wrong admin password rejected
    bad_adm = client.post("/admin/login", data={"username": "admin", "password": "wrongpassword"})
    assert bad_adm.status_code == 401

    # Valid admin login succeeds
    ok_adm = client.post(
        "/admin/login",
        data={"username": "admin", "password": "KrishiAdmin@2026"},
        follow_redirects=False,
    )
    assert ok_adm.status_code == 303
    assert ok_adm.headers["location"] == "/admin/dashboard"

    dash = client.get("/admin/dashboard")
    assert dash.status_code == 200
    assert "Admin Dashboard Summary" in dash.text
