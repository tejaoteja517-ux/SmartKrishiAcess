"""Tests for the rule-based Kannada agricultural assistant engine."""

from __future__ import annotations

from fastapi.testclient import TestClient

from assistant.assistant_service import process_farmer_query


def test_kannada_question_phrasings_and_mixed_queries(isolated_db):
    phrasings = [
        "ಇವತ್ತು ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?",
        "ಟೊಮೇಟೊದ ಇಂದಿನ ದರ ತಿಳಿಸಿ.",
        "ಟೊಮೇಟೊವನ್ನು ಇಂದು ಎಷ್ಟು ರೂಪಾಯಿಗೆ ಮಾರಬಹುದು?",
        "ಇವತ್ತು ಟೊಮೇಟೊಗೆ ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ಎಷ್ಟು ಬೆಲೆ ಇದೆ?",
        "ಟೊಮೇಟೊ ಬೆಲೆ ಹೇಳಿ.",
        "tomato price today mysuru",
        "ತೊಮೆಟೊ ರೇಟ್ ಎಷ್ಟು?",  # Spelling mistake / STT variation
    ]
    for q in phrasings:
        res = process_farmer_query(q, session_key="test-phrasing", farmer_id=1, farmer_default_district_id=1)
        assert res["intent"] in ("current_crop_price", "crop_price_by_district")
        assert res["response_type"] == "answer"
        assert "ಟೊಮೇಟೊ" in res["answer_kn"]
        assert "ಮೈಸೂರು" in res["answer_kn"]


def test_multi_turn_followup_context(isolated_db):
    skey = "test-followup-1"
    # Turn 1: Ask Tomato price (defaults to Mysuru district=1)
    r1 = process_farmer_query("ಇವತ್ತು ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?", session_key=skey, farmer_id=1, farmer_default_district_id=1)
    assert "ಟೊಮೇಟೊ" in r1["answer_kn"]
    assert "ಮೈಸೂರು" in r1["answer_kn"]

    # Turn 2: Ask Onion without district -> uses farmer's Mysuru district
    r2 = process_farmer_query("ಈರುಳ್ಳಿ ಬೆಲೆ ಎಷ್ಟು?", session_key=skey, farmer_id=1, farmer_default_district_id=1)
    assert "ಈರುಳ್ಳಿ" in r2["answer_kn"]
    assert "ಮೈಸೂರು" in r2["answer_kn"]

    # Turn 3: Follow-up only with district -> keeps Onion from context, switches to Shivamogga!
    r3 = process_farmer_query("ಶಿವಮೊಗ್ಗದಲ್ಲಿ ಎಷ್ಟು?", session_key=skey, farmer_id=1, farmer_default_district_id=1)
    assert r3["intent"] == "crop_price_by_district"
    assert "ಈರುಳ್ಳಿ" in r3["answer_kn"]
    assert "ಶಿವಮೊಗ್ಗ" in r3["answer_kn"]


def test_all_intents_and_honest_unavailable_handling(isolated_db):
    # APMC specific
    apmc_r = process_farmer_query("ಯಶವಂತಪುರ ಎಪಿಎಂಸಿ ಟೊಮೇಟೊ ಬೆಲೆ", session_key="t-apmc", farmer_id=1, farmer_default_district_id=1)
    assert apmc_r["intent"] == "apmc_specific_price"
    assert "ಯಶವಂತಪುರ" in apmc_r["answer_kn"]

    # Historical
    hist_r = process_farmer_query("ನಿನ್ನೆ ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟಿತ್ತು?", session_key="t-hist", farmer_id=1, farmer_default_district_id=1)
    assert hist_r["intent"] == "historical_crop_price"
    assert hist_r["response_type"] == "answer"

    # Highest & Lowest
    hi_r = process_farmer_query("ಯಾವ ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ಟೊಮೇಟೊ ಹೆಚ್ಚಿನ ಬೆಲೆ ಇದೆ?", session_key="t-hi", farmer_id=1, farmer_default_district_id=1)
    assert hi_r["intent"] == "highest_market_price"
    assert "ಕೋಲಾರ" in hi_r["answer_kn"]  # Kolar has 2550 highest modal in seed data

    lo_r = process_farmer_query("ಯಾವ ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ಟೊಮೇಟೊ ಕಡಿಮೆ ಬೆಲೆ ಇದೆ?", session_key="t-lo", farmer_id=1, farmer_default_district_id=1)
    assert lo_r["intent"] == "lowest_market_price"

    # Compare
    cmp_r = process_farmer_query("ಟೊಮೇಟೊ ಬೆಲೆ ಹೋಲಿಸಿ", session_key="t-cmp", farmer_id=1, farmer_default_district_id=1)
    assert cmp_r["intent"] == "compare_crop_prices"
    assert "ವ್ಯತ್ಯಾಸ" in cmp_r["answer_kn"]

    # Crop Info
    info_r = process_farmer_query("ಟೊಮೇಟೊ ಕೀಟ ನಿಯಂತ್ರಣ ಮಾಹಿತಿ", session_key="t-info", farmer_id=1, farmer_default_district_id=1)
    assert info_r["intent"] == "crop_information"
    assert "ಕೀಟ" in info_r["answer_kn"]

    # FAQ
    faq_r = process_farmer_query("ಮೋಡಲ್ ಬೆಲೆ ಎಂದರೇನು?", session_key="t-faq", farmer_id=1, farmer_default_district_id=1)
    assert faq_r["intent"] == "agricultural_faq"
    assert "ಮೋಡಲ್" in faq_r["answer_kn"]

    # Gov schemes
    sch_r = process_farmer_query("ಕೃಷಿಗೆ ಸಂಬಂಧಿಸಿದ ಸರ್ಕಾರಿ ಯೋಜನೆಗಳು ಯಾವುವು?", session_key="t-sch", farmer_id=1, farmer_default_district_id=1)
    assert sch_r["intent"] == "government_scheme"
    assert "PM-KISAN" in sch_r["answer_kn"]

    # Market info
    mkt_r = process_farmer_query("ಬಂಡಿಪಾಳ್ಯ ಎಪಿಎಂಸಿ ವಿಳಾಸ ಮತ್ತು ಸಮಯ", session_key="t-mkt", farmer_id=1, farmer_default_district_id=1)
    assert mkt_r["intent"] == "market_information"
    assert "ಬಂಡಿಪಾಳ್ಯ" in mkt_r["answer_kn"]

    # Ambiguous query without crop -> asks clarification, never fabricates
    amb_r = process_farmer_query("ಇವತ್ತಿನ ಬೆಲೆ ಎಷ್ಟು?", session_key="t-amb", farmer_id=1, farmer_default_district_id=1)
    assert amb_r["response_type"] == "clarification"

    # Unavailable record (e.g., Cotton in Mysuru does not exist in seed data) -> honest unavailable
    unavail_r = process_farmer_query("ಮೈಸೂರು ಹತ್ತಿ ಬೆಲೆ ಎಷ್ಟು?", session_key="t-unav", farmer_id=1, farmer_default_district_id=1)
    assert unavail_r["response_type"] == "unavailable"
    assert "ಲಭ್ಯವಿಲ್ಲ" in unavail_r["answer_kn"]


def test_apmc_query_is_strict_to_crop_and_date(isolated_db):
    from assistant.assistant_service import process_farmer_query
    from assistant.date_utils import kolkata_today

    target_date = kolkata_today().isoformat()
    result = process_farmer_query(
        f"ಬಂಡಿಪಾಳ್ಯ ಎಪಿಎಂসি ಟೊಮೇಟೊ ಬೆಲೆ {target_date}",
        session_key="t-strict-apmc",
        farmer_id=None,
        farmer_default_district_id=None,
    )

    cards = result.get("cards", [])
    assert cards
    assert all(card["crop_en"] == "Tomato" for card in cards)
    assert all(card["apmc_en"] == "Bandipalya APMC Mysuru" for card in cards)
    assert all(card["price_date"] == target_date for card in cards)


def test_explicit_past_date_is_not_replaced_by_today(isolated_db):
    from assistant.assistant_service import process_farmer_query
    from datetime import timedelta
    from assistant.date_utils import kolkata_today

    target_date = (kolkata_today() - timedelta(days=3)).isoformat()
    result = process_farmer_query(
        f"Tomato Bandipalya APMC price {target_date}",
        session_key="t-explicit-date",
        farmer_id=None,
        farmer_default_district_id=None,
    )

    assert result["response_type"] == "answer"
    cards = result.get("cards", [])
    assert cards
    assert all(card["crop_en"] == "Tomato" for card in cards)
    assert all(card["apmc_en"] == "Bandipalya APMC Mysuru" for card in cards)
    assert all(card["price_date"] == target_date for card in cards)


def test_assistant_api_endpoint_for_logged_in_farmer(client: TestClient):
    client.post("/login", data={"name": "ರಮೇಶ್", "mobile": "9876543210", "district_id": 1})
    resp = client.post("/api/assistant/ask", json={"query": "ಇವತ್ತು ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["intent"] == "current_crop_price"
    assert data["latency_ms"] >= 0
    assert "ಟೊಮೇಟೊ" in data["answer_kn"]
