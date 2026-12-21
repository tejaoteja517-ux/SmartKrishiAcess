"""Audio utility helpers: safe chunking for long Kannada answers, file sanitization, and cleanup."""

from __future__ import annotations

import hashlib
import re
import time
from pathlib import Path

from config import AUDIO_OUTPUT_DIR


def chunk_kannada_text(text: str, max_chars: int = 180) -> list[str]:
    """
    Split long Kannada answers cleanly along sentence boundaries (., !, ?, newline)
    so both server TTS and browser SpeechSynthesis handle long answers smoothly.
    """
    clean = re.sub(r"\s+", " ", (text or "").replace("\n", ". ")).strip()
    if not clean:
        return []

    sentences = re.split(r"(?<=[.!?।])\s+", clean)
    chunks: list[str] = []
    current = ""
    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        if len(current) + len(sent) + 1 <= max_chars:
            current = f"{current} {sent}".strip()
        else:
            if current:
                chunks.append(current)
            if len(sent) <= max_chars:
                current = sent
            else:
                # Split very long clauses on commas or spaces
                words = sent.split(" ")
                buf = ""
                for w in words:
                    if len(buf) + len(w) + 1 <= max_chars:
                        buf = f"{buf} {w}".strip()
                    else:
                        if buf:
                            chunks.append(buf)
                        buf = w
                current = buf
    if current:
        chunks.append(current)
    return chunks


def make_audio_cache_path(text: str, ext: str = "wav") -> Path:
    AUDIO_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:20]
    return AUDIO_OUTPUT_DIR / f"tts_{digest}.{ext}"


def cleanup_old_audio_files(max_age_seconds: int = 3600 * 24) -> int:
    if not AUDIO_OUTPUT_DIR.exists():
        return 0
    now = time.time()
    removed = 0
    for f in AUDIO_OUTPUT_DIR.glob("tts_*.*"):
        try:
            if now - f.stat().st_mtime > max_age_seconds:
                f.unlink()
                removed += 1
        except OSError:
            pass
    return removed


def is_valid_wav_bytes(data: bytes) -> bool:
    return len(data) >= 44 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"
