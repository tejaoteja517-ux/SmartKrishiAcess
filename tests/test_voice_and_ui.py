"""Tests for Kannada STT correction, TTS synthesis, accessibility mode, and UI route rendering."""

from __future__ import annotations

import base64
import io
import wave

from fastapi.testclient import TestClient


def test_voice_stt_correction_and_tts_endpoints(client: TestClient, monkeypatch):
    # STT capabilities
    caps = client.get("/api/voice/capabilities")
    assert caps.status_code == 200
    assert "stt" in caps.json() and "tts" in caps.json()

    # Kannada STT error correction dictionary
    corr = client.post(
        "/api/voice/correct-transcript",
        json={"transcript": "ಶಿವಮೊಗ್ಗಾ ತೊಮೆಟೊ ಬೆಲೆ ಎಷ್ಟು"},
    )
    assert corr.status_code == 200
    cdata = corr.json()
    assert cdata["changed"] is True
    assert "ಶಿವಮೊಗ್ಗ" in cdata["corrected_transcript"]
    assert "ಟೊಮೇಟೊ" in cdata["corrected_transcript"]

    # Invalid WAV rejected cleanly
    bad_wav = client.post(
        "/api/voice/stt-wav",
        files={"audio": ("test.wav", b"not-a-wav-file", "audio/wav")},
    )
    assert bad_wav.status_code == 200
    assert bad_wav.json()["success"] is False

    wav_buffer = io.BytesIO()
    with wave.open(wav_buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(22050)
        wav_file.writeframes(b"\0\0" * 220)
    wav_base64 = base64.b64encode(wav_buffer.getvalue()).decode("ascii")
    sarvam_requests = []

    class MockResponse:
        status_code = 200

        @staticmethod
        def json():
            return {"audios": [wav_base64]}

    def mock_sarvam_post(url, headers, json, timeout):
        sarvam_requests.append((url, headers, json))
        return MockResponse()

    monkeypatch.setenv("SARVAM_API_KEY", "test-sarvam-key")
    monkeypatch.setattr("voice.tts.httpx.post", mock_sarvam_post)

    exact_text = "ನಮಸ್ಕಾರ ರೈತರೇ, ಇಂದು ದಾವಣಗೆರೆ ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ ಈರುಳ್ಳಿ ಬೆಲೆ ಕ್ವಿಂಟಾಲ್‌ಗೆ ಎರಡು ಸಾವಿರದ ಐನೂರು ರೂಪಾಯಿ. Today's market price is ₹2,500 per quintal."
    tts = client.post("/api/voice/tts", json={"text": exact_text, "allow_online_fallback": False})
    assert tts.status_code == 200
    tdata = tts.json()
    assert tdata["success"] is True
    assert tdata["browser_lang"] == "kn-IN"
    assert tdata["audio_url"]
    assert sarvam_requests[0][0] == "https://api.sarvam.ai/text-to-speech"
    spoken_text = sarvam_requests[0][2]["text"]
    assert "Today" not in spoken_text
    assert "market" not in spoken_text
    assert "ನಮಸ್ಕಾರ" in spoken_text
    assert "ದಾವಣಗೆರೆ" in spoken_text
    assert sarvam_requests[0][2]["language_code"] == "kn-IN"
    assert sarvam_requests[0][2]["model"] == "bulbul:v4-flash"


def test_all_ui_pages_render_cleanly(client: TestClient):
    # Public landing & login
    assert client.get("/").status_code == 200
    assert client.get("/login").status_code == 200
    assert client.get("/health").status_code == 200

    # Farmer pages
    client.post("/login", data={"name": "ರಮೇಶ್ ಗೌಡ", "mobile": "9876543210", "district_id": 1})
    for path in (
        "/dashboard",
        "/assistant",
        "/assistant?mode=accessibility",
        "/compare",
        "/agri-info",
        "/crops/1",
        "/schemes",
        "/alerts",
        "/profile",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, f"Failed rendering {path}"

    # Admin pages
    client.post("/admin/login", data={"username": "admin", "password": "KrishiAdmin@2026"})
    for path in (
        "/admin/dashboard",
        "/admin/prices",
        "/admin/catalog",
        "/admin/knowledge",
        "/admin/history",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, f"Failed rendering {path}"
