"""
Modular Kannada Speech-to-Text (STT) and Post-Transcription Correction Engine.

Offline-first architecture:
1. Checks if a local offline Vosk Kannada model is installed under models/vosk-model-kn.
2. Uses browser Web Speech API (kn-IN) as interactive microphone capture when no local
   Vosk model is present—honestly reporting engine mode and availability.
3. Applies Kannada agricultural, crop, district, and APMC correction dictionaries
   to fix common STT mistakes while displaying both raw and corrected text so the
   farmer can verify/edit before submitting.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Optional

from assistant.fuzzy_matcher import best_fuzzy_match
from assistant.kannada_dictionary import (
    STT_CORRECTIONS,
    get_dictionary_snapshot,
)
from assistant.query_normalizer import normalize_query
from config import BASE_DIR
from voice.audio_utils import is_valid_wav_bytes

try:
    import vosk  # type: ignore
    HAS_VOSK = True
except ImportError:
    vosk = None
    HAS_VOSK = False

LOCAL_VOSK_MODEL_DIR = Path(
    os.environ.get("SMART_KRISHI_VOSK_KN_MODEL", str(BASE_DIR / "models" / "vosk-model-kn"))
)


def get_stt_capabilities() -> dict[str, Any]:
    local_model_ready = HAS_VOSK and LOCAL_VOSK_MODEL_DIR.exists()
    return {
        "local_offline_vosk_ready": local_model_ready,
        "local_model_path": str(LOCAL_VOSK_MODEL_DIR),
        "browser_web_speech_supported": True,
        "active_mode": "local_offline_vosk" if local_model_ready else "browser_speech_or_manual",
        "honest_note": (
            "Local offline Vosk Kannada model active."
            if local_model_ready
            else "No offline Kannada Vosk model installed on disk; microphone capture uses browser SpeechRecognition (requires browser support/connectivity) or manual Kannada text/voice edit."
        ),
    }


def correct_kannada_transcript(raw_transcript: str) -> dict[str, Any]:
    """
    Correct common Kannada STT transcription errors using agricultural, crop,
    district, and APMC dictionaries without silently changing user intent.
    Returns raw, corrected, and explicit list of applied corrections.
    """
    if not raw_transcript or not raw_transcript.strip():
        return {
            "raw_transcript": "",
            "corrected_transcript": "",
            "changed": False,
            "corrections_applied": [],
        }

    text = re.sub(r"\s+", " ", raw_transcript.strip())
    corrections_applied: list[dict[str, str]] = []

    # 1. Exact phrase / common STT mistake replacements
    for wrong, right in STT_CORRECTIONS.items():
        if wrong in text and wrong != right:
            text = text.replace(wrong, right)
            corrections_applied.append({"from": wrong, "to": right, "reason": "stt_dictionary"})

    # 2. Fuzzy token-level check against DB crops and districts (only high-confidence >= 0.80)
    snap = get_dictionary_snapshot()
    nq = normalize_query(text)
    tokens = text.split(" ")
    updated_tokens: list[str] = []

    for tok in tokens:
        clean_tok = re.sub(r"[?.,!]+", "", tok)
        if len(clean_tok) < 3:
            updated_tokens.append(tok)
            continue

        # Skip if already an exact known crop or district
        low_or_raw = clean_tok.lower() if clean_tok.isascii() else clean_tok
        if low_or_raw in snap.crop_targets or low_or_raw in snap.district_targets:
            updated_tokens.append(tok)
            continue

        crop_fuzzy = best_fuzzy_match([low_or_raw], snap.crop_targets, threshold=0.80)
        if crop_fuzzy:
            _, canon_kn, score, _ = crop_fuzzy
            if canon_kn != clean_tok:
                corrections_applied.append(
                    {"from": clean_tok, "to": canon_kn, "reason": f"crop_fuzzy ({score:.2f})"}
                )
                updated_tokens.append(tok.replace(clean_tok, canon_kn))
                continue

        dist_fuzzy = best_fuzzy_match([low_or_raw], snap.district_targets, threshold=0.82)
        if dist_fuzzy:
            _, canon_kn, score, _ = dist_fuzzy
            if canon_kn != clean_tok:
                corrections_applied.append(
                    {"from": clean_tok, "to": canon_kn, "reason": f"district_fuzzy ({score:.2f})"}
                )
                updated_tokens.append(tok.replace(clean_tok, canon_kn))
                continue

        updated_tokens.append(tok)

    corrected = " ".join(updated_tokens)
    return {
        "raw_transcript": raw_transcript.strip(),
        "corrected_transcript": corrected,
        "changed": corrected != raw_transcript.strip(),
        "corrections_applied": corrections_applied,
        "normalized_preview": nq.normalized_text,
    }


def transcribe_wav_bytes(wav_bytes: bytes) -> dict[str, Any]:
    """
    Attempt local offline WAV transcription if Vosk Kannada model is installed.
    Never fakes transcription or silently calls an external API.
    """
    if not is_valid_wav_bytes(wav_bytes):
        return {
            "success": False,
            "mode": "invalid_audio",
            "error_kn": "ದಯವಿಟ್ಟು ಮಾನ್ಯವಾದ WAV ಆಡಿಯೋ ಕಡತವನ್ನು ನೀಡಿ (Invalid WAV audio).",
        }

    caps = get_stt_capabilities()
    if not caps["local_offline_vosk_ready"] or vosk is None:
        return {
            "success": False,
            "mode": "unavailable_offline",
            "error_kn": (
                "ಸ್ಥಳೀಯ ಆಫ್‌ಲೈನ್ ಕನ್ನಡ Vosk ಮಾದರಿ ಈ ಗಣಕದಲ್ಲಿ ಲಭ್ಯವಿಲ್ಲ. "
                "ದಯವಿಟ್ಟು ಬ್ರೌಸರ್ ಮೈಕ್ರೋಫೋನ್ (Web Speech API) ಅಥವಾ ಕನ್ನಡ ಪಠ್ಯ ಟೈಪಿಂಗ್ ಬಳಸಿ."
            ),
            "capabilities": caps,
        }

    try:
        model = vosk.Model(str(LOCAL_VOSK_MODEL_DIR))
        rec = vosk.KaldiRecognizer(model, 16000)
        rec.AcceptWaveform(wav_bytes[44:])
        result = json.loads(rec.FinalResult())
        raw_text = result.get("text", "").strip()
        if not raw_text:
            return {
                "success": False,
                "mode": "local_offline_vosk",
                "error_kn": "ಧ್ವನಿ ಸ್ಪಷ್ಟವಾಗಿ ಗುರುತಿಸಲಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ ಅಥವಾ ಟೈಪ್ ಮಾಡಿ.",
            }
        corrected = correct_kannada_transcript(raw_text)
        return {
            "success": True,
            "mode": "local_offline_vosk",
            **corrected,
        }
    except Exception as exc:
        return {
            "success": False,
            "mode": "local_offline_vosk_error",
            "error_kn": f"ಧ್ವನಿ ಗುರುತಿಸುವಿಕೆಯಲ್ಲಿ ದೋಷ: {exc}",
        }
