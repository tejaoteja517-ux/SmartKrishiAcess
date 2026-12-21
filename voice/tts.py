"""Sarvam AI Kannada Text-to-Speech (TTS) Engine."""

from __future__ import annotations

import base64
import binascii
import io
import re
import wave

import httpx

from config import settings
from voice.audio_utils import chunk_kannada_text, make_audio_cache_path


SARVAM_TTS_URL = "https://api.sarvam.ai/text-to-speech"
SARVAM_MODEL = "bulbul:v4-flash"
SARVAM_LANGUAGE_CODE = "kn-IN"
SARVAM_SPEAKER = "chaitra_kn_narration"


_KANNADA_RE = re.compile("[{}-{}]".format(chr(0x0C80), chr(0x0CFF)))

_ONES = (
    "ಸೊನ್ನೆ", "ಒಂದು", "ಎರಡು", "ಮೂರು", "ನಾಲ್ಕು", "ಐದು", "ಆರು", "ಏಳು", "ಎಂಟು", "ಒಂಬತ್ತು",
    "ಹತ್ತು", "ಹನ್ನೊಂದು", "ಹನ್ನೆರಡು", "ಹದಿಮೂರು", "ಹದಿನಾಲ್ಕು", "ಹದಿನೈದು", "ಹದಿನಾರು",
    "ಹದಿನೇಳು", "ಹದಿನೆಂಟು", "ಹತ್ತೊಂಬತ್ತು", "ಇಪ್ಪತ್ತು", "ಇಪ್ಪತ್ತೊಂದು", "ಇಪ್ಪತ್ತೆರಡು",
    "ಇಪ್ಪತ್ತಮೂರು", "ಇಪ್ಪತ್ತನಾಲ್ಕು", "ಇಪ್ಪತ್ತೈದು", "ಇಪ್ಪತ್ತಾರು", "ಇಪ್ಪತ್ತೇಳು",
    "ಇಪ್ಪತ್ತೆಂಟು", "ಇಪ್ಪತ್ತೊಂಬತ್ತು", "ಮೂವತ್ತು", "ಮೂವತ್ತೊಂದು", "ಮೂವತ್ತೆರಡು",
    "ಮೂವತ್ತಮೂರು", "ಮೂವತ್ತನಾಲ್ಕು", "ಮೂವತ್ತೈದು", "ಮೂವತ್ತಾರು", "ಮೂವತ್ತೇಳು",
    "ಮೂವತ್ತೆಂಟು", "ಮೂವತ್ತೊಂಬತ್ತು", "ನಲವತ್ತು", "ನಲವತ್ತೊಂದು", "ನಲವತ್ತೆರಡು",
    "ನಲವತ್ತಮೂರು", "ನಲವತ್ತನಾಲ್ಕು", "ನಲವತ್ತೈದು", "ನಲವತ್ತಾರು", "ನಲವತ್ತೇಳು",
    "ನಲವತ್ತೆಂಟು", "ನಲವತ್ತೊಂಬತ್ತು", "ಐವತ್ತು", "ಐವತ್ತೊಂದು", "ಐವತ್ತೆರಡು",
    "ಐವತ್ತಮೂರು", "ಐವತ್ತನಾಲ್ಕು", "ಐವತ್ತೈದು", "ಐವತ್ತಾರು", "ಐವತ್ತೇಳು",
    "ಐವತ್ತೆಂಟು", "ಐವತ್ತೊಂಬತ್ತು", "ಅರವು", "ಅರವತ್ತೊಂದು", "ಅರವತ್ತೆರಡು",
    "ಅರವತ್ತಮೂರು", "ಅರವತ್ತನಾಲ್ಕು", "ಅರವತ್ತೈದು", "ಅರವತ್ತಾರು", "ಅರವತ್ತೇಳು",
    "ಅರವತ್ತೆಂಟು", "ಅರವತ್ತೊಂಬತ್ತು", "ಎಪ್ಪತ್ತು", "ಎಪ್ಪತ್ತೊಂದು", "ಎಪ್ಪತ್ತೆರಡು",
    "ಎಪ್ಪತ್ತಮೂರು", "ಎಪ್ಪತ್ತನಾಲ್ಕು", "ಎಪ್ಪತ್ತೈದು", "ಎಪ್ಪತ್ತಾರು", "ಎಪ್ಪತ್ತೇಳು",
    "ಎಪ್ಪತ್ತೆಂಟು", "ಎಪ್ಪತ್ತೊಂಬತ್ತು", "ಎಂಬತ್ತು", "ಎಂಬತ್ತೊಂದು", "ಎಂಬತ್ತೆರಡು",
    "ಎಂಬತ್ತಮೂರು", "ಎಂಬತ್ತನಾಲ್ಕು", "ಎಂಬತ್ತೈದು", "ಎಂಬತ್ತಾರು", "ಎಂಬತ್ತೇಳು",
    "ಎಂಬತ್ತೆಂಟು", "ಎಂಬತ್ತೊಂಬತ್ತು", "ತೊಂಬತ್ತು", "ತೊಂಬತ್ತೊಂದು", "ತೊಂಬತ್ತೆರಡು",
    "ತೊಂಬತ್ತಮೂರು", "ತೊಂಬತ್ತನಾಲ್ಕು", "ತೊಂಬತ್ತೈದು", "ತೊಂಬತ್ತಾರು", "ತೊಂಬತ್ತೇಳು",
    "ತೊಂಬತ್ತೆಂಟು", "ತೊಂಬತ್ತೊಂಬತ್ತು",
)


def _number_to_kannada(number: int) -> str:
    if number < 0:
        return "ऋಣ " + _number_to_kannada(-number)
    if number == 0:
        return "ಸೊನ್ನೆ"
    if number < 100:
        return _ONES[number]
    if number < 1000:
        hundreds, remainder = divmod(number, 100)
        if hundreds == 1:
            hundred_word = "ನೂರು"
        elif hundreds == 5:
            hundred_word = "ಐನೂರು"
        else:
            hundred_word = f"{_ONES[hundreds]} ನೂರು"
        return hundred_word if remainder == 0 else f"{hundred_word} {_number_to_kannada(remainder)}"
    if number < 100_000:
        thousands, remainder = divmod(number, 1000)
        thousands_word = "ಒಂದು ಸಾವಿರ" if thousands == 1 else f"{_number_to_kannada(thousands)} ಸಾವಿರ"
        if remainder == 0:
            return thousands_word
        if thousands == 1:
            return f"ಒಂದು ಸಾವಿರದ {_number_to_kannada(remainder)}"
        return f"{_number_to_kannada(thousands)} ಸಾವಿರದ {_number_to_kannada(remainder)}"
    if number < 10_000_000:
        lakhs, remainder = divmod(number, 100_000)
        lakhs_word = "ಒಂದು ಲಕ್ಷ" if lakhs == 1 else f"{_number_to_kannada(lakhs)} ಲಕ್ಷ"
        return lakhs_word if remainder == 0 else f"{lakhs_word} {_number_to_kannada(remainder)}"
    crores, remainder = divmod(number, 10_000_000)
    crores_word = "ಒಂದು ಕೋಟಿ" if crores == 1 else f"{_number_to_kannada(crores)} ಕೋಟಿ"
    return crores_word if remainder == 0 else f"{crores_word} {_number_to_kannada(remainder)}"


def _convert_number_token(match: re.Match[str], currency: bool = False) -> str:
    raw = re.sub(r"[₹,\s]", "", match.group(0))
    if "." in raw:
        whole, fraction = raw.split(".", 1)
        result = f"{_number_to_kannada(int(whole or '0'))} ದಶಮಾಂಶ {_number_to_kannada(int(fraction))}"
    else:
        result = _number_to_kannada(int(raw))
    return f"{result} ರೂಪಾಯಿ" if currency else result


def prepare_kannada_tts_text(text: str) -> str:
    """Keep only Kannada portions and convert numeric/currency text to Kannada words."""
    text = re.sub(r"(?is)<[^>]*>", " ", text)
    text = re.sub(r"https?://\S+|www\.\S+", " ", text)
    text = re.sub(r"[*_`#>|~\[\]{}]", " ", text)

    segments = re.split(r"(?<=[.!?।\n])", text)
    output: list[str] = []
    for segment in segments:
        if not _KANNADA_RE.search(segment):
            continue
        segment = re.sub(
            r"₹\s*\d+(?:,\d{3})*(?:\.\d+)?",
            lambda m: _convert_number_token(m, currency=True),
            segment,
        )
        segment = re.sub(r"(?<![\d.])\d+(?:,\d{3})*(?:\.\d+)?(?![\d.])", _convert_number_token, segment)
        segment = re.sub(r"[A-Za-z]+", " ", segment)
        segment = re.sub(r"[^\u0C80-\u0CFF\s]", " ", segment)
        segment = re.sub(r"\s+", " ", segment).strip(" .,:;/-")
        if segment and _KANNADA_RE.search(segment):
            output.append(segment)
    return " ".join(output).strip()


def get_tts_capabilities() -> dict[str, object]:
    return {
        "provider": "Sarvam AI",
        "model": SARVAM_MODEL,
        "language_code": SARVAM_LANGUAGE_CODE,
        "configured": bool(settings.get_sarvam_api_key()),
        "browser_speech_synthesis": False,
        "honest_note": (
            "Sarvam AI Bulbul V4 Flash Kannada TTS is configured."
            if settings.get_sarvam_api_key()
            else "SARVAM_API_KEY is not configured in .env."
        ),
    }


def synthesize_kannada_speech(text: str, allow_online_fallback: bool | None = None) -> dict[str, object]:
    clean_text = prepare_kannada_tts_text(text or "")
    if not clean_text:
        return {
            "success": False,
            "mode": "empty",
            "error_kn": "ಓದಲು ಯಾವುದೇ ಪಠ್ಯವಿಲ್ಲ.",
            "segments": [],
        }

    api_key = settings.get_sarvam_api_key()
    if not api_key:
        return {
            "success": False,
            "mode": "configuration_error",
            "error_kn": "Sarvam TTS ಅನ್ನು ಈಗಲೂ ಕಾನ್ಫಿಗರ್ ಮಾಡಲಾಗಿಲ್ಲ.",
            "segments": chunk_kannada_text(clean_text, max_chars=180),
        }

    wav_path = make_audio_cache_path(clean_text, ext="wav")
    if not wav_path.exists() or wav_path.stat().st_size < 44:
        sarvam_segments = chunk_kannada_text(clean_text, max_chars=2400) or [clean_text]
        audio_segments: list[bytes] = []
        for segment in sarvam_segments:
            payload = {
                "text": segment,
                "language_code": SARVAM_LANGUAGE_CODE,
                "speaker": SARVAM_SPEAKER,
                "model": SARVAM_MODEL,
                "pace": 1.0,
                "pitch": 0.0,
                "loudness": 1.0,
                "speech_sample_rate": 22050,
                "enable_preprocessing": True,
                "output_audio_codec": "wav",
            }
            try:
                response = httpx.post(
                    SARVAM_TTS_URL,
                    headers={"api-subscription-key": api_key, "Content-Type": "application/json"},
                    json=payload,
                    timeout=60.0,
                )
            except httpx.HTTPError:
                return {
                    "success": False,
                    "mode": "sarvam_unavailable",
                    "error_kn": "Sarvam TTS ಸೇವೆ ಲಭ್ಯವಿಲ್ಲ.",
                    "segments": chunk_kannada_text(clean_text, max_chars=180),
                }

            if response.status_code >= 400:
                return {
                    "success": False,
                    "mode": "sarvam_error",
                    "error_kn": f"Sarvam TTS ದೋಷ (HTTP {response.status_code}).",
                    "segments": chunk_kannada_text(clean_text, max_chars=180),
                }

            try:
                audios = response.json().get("audios") or []
                if not audios:
                    raise ValueError("No audio returned")
                audio_segments.append(base64.b64decode(audios[0], validate=True))
            except (binascii.Error, ValueError, TypeError):
                return {
                    "success": False,
                    "mode": "sarvam_invalid_response",
                    "error_kn": "Sarvam TTS ಮಾನ್ಯವಾದ ಆಡಿಯೋ ಹಿಂತಿರುಗಿಸಿಲ್ಲ.",
                    "segments": chunk_kannada_text(clean_text, max_chars=180),
                }

        try:
            with wave.open(io.BytesIO(audio_segments[0]), "rb") as first_wave:
                params = first_wave.getparams()
                frames = [first_wave.readframes(first_wave.getnframes())]
            for audio in audio_segments[1:]:
                with wave.open(io.BytesIO(audio), "rb") as segment_wave:
                    frames.append(segment_wave.readframes(segment_wave.getnframes()))
            with wave.open(str(wav_path), "wb") as output_wave:
                output_wave.setparams(params)
                for frame_data in frames:
                    output_wave.writeframes(frame_data)
        except wave.Error:
            wav_path.write_bytes(audio_segments[0])

    return {
        "success": True,
        "mode": "sarvam_bulbul_v4_flash",
        "is_offline": False,
        "audio_url": f"/static/audio/tts/{wav_path.name}",
        "segments": chunk_kannada_text(clean_text, max_chars=180),
        "browser_lang": SARVAM_LANGUAGE_CODE,
    }
