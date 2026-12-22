"""
Kannada and mixed Kannada-English query normalization.
Handles Unicode NFC, zero-width characters, punctuation cleanup, common Kannada
case/inflection suffixes, and phonetic/STT spelling variations.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# Common Kannada nominal case suffixes / postpositions sorted longest-first
KANNADA_SUFFIXES = (
    "ಯಲ್ಲಿರುವ",
    "ನಲ್ಲಿರುವ",
    "ದಲ್ಲಿರುವ",
    "ಗಳನ್ನು",
    "ಗಳಿಗೆ",
    "ಗಳಲ್ಲಿ",
    "ಗಳಿಂದ",
    "ವನ್ನು",
    "ಯನ್ನು",
    "ಯಲ್ಲಿ",
    "ನಲ್ಲಿ",
    "ದಲ್ಲಿ",
    "ಗಿಂತ",
    "ವರೆಗೆ",
    "ದಿಂದ",
    "ಯಿಂದ",
    "ನಿಂದ",
    "ಕ್ಕೆ",
    "ಗೆ",
    "ದ",
    "ಯ",
    "ನ",
    "ು",
)

# Common speech-to-text / regional Kannada word normalizations
PHONETIC_REPLACEMENTS = {
    "ಇವತ್ತಿನ": "ಇವತ್ತು",
    "ಇಂದಿನ": "ಇಂದು",
    "ಇವತ್ತ": "ಇವತ್ತು",
    "ಎಷ್ಟಿದೆ": "ಎಷ್ಟು ಇದೆ",
    "ಎಷ್ಟಾಗುತ್ತೆ": "ಎಷ್ಟು ಆಗುತ್ತೆ",
    "ಎಷ್ಟಾಗಿದೆ": "ಎಷ್ಟು ಆಗಿದೆ",
    "ಹೇಳ್ರಿ": "ಹೇಳಿ",
    "ತಿಳಿಸ್ರಿ": "ತಿಳಿಸಿ",
    "ರೇಟ್": "ಬೆಲೆ",
    "ಪ್ರೈಸ್": "ಬೆಲೆ",
    "ದರ": "ಬೆಲೆ",
    "ಕಾಸ್ಟ್": "ಬೆಲೆ",
    "ರೇಟು": "ಬೆಲೆ",
    "ರೇಟ": "ಬೆಲೆ",
    "ಮಾರ್ಕೆಟ್": "ಮಾರುಕಟ್ಟೆ",
    "ಮಾರ್ಕೆಟಲ್ಲಿ": "ಮಾರುಕಟ್ಟೆ",
    "ಮಾರುಕಟ್ಟೆಯಲ್ಲಿ": "ಮಾರುಕಟ್ಟೆ",
    "ಯಾರ್ಡ್": "ಎಪಿಎಂಸಿ",
    "ಯಾರ್ಡಲ್ಲಿ": "ಎಪಿಎಂಸಿ",
    "apmc": "ಎಪಿಎಂಸಿ",
    "ಎಪಿಎಂಸಿಯಲ್ಲಿ": "ಎಪಿಎಂಸಿ",
    "ಜಿಲ್ಲೆಯಲ್ಲಿ": "ಜಿಲ್ಲೆ",
    "ಜಿಲ್ಲೆಯ": "ಜಿಲ್ಲೆ",
    "ಜಿಲ್ಲೆ": "ಜಿಲ್ಲೆ",
    "ನಂಗೆ": "ನನಗೆ",
    "ನಮ್ಮ": "ನನ್ನ",
}


@dataclass
class NormalizedQuery:
    raw_text: str
    cleaned_text: str
    normalized_text: str
    tokens: list[str]
    stemmed_tokens: list[str]
    ngrams: list[str]


def strip_kannada_suffix(token: str) -> str:
    """Strip common Kannada nominal suffixes while preserving root words (>= 2 chars)."""
    if not token or token.isascii():
        return token
    for suffix in KANNADA_SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 2:
            return token[: -len(suffix)]
    return token


def _build_ngrams(tokens: list[str], max_n: int = 3) -> list[str]:
    grams: list[str] = []
    for n in range(max_n, 0, -1):
        for i in range(len(tokens) - n + 1):
            grams.append(" ".join(tokens[i : i + n]))
    return grams


def normalize_query(raw_text: str) -> NormalizedQuery:
    if not raw_text:
        return NormalizedQuery("", "", "", [], [], [])

    # Unicode NFC + remove invisible zero-width joiners/spaces
    text = unicodedata.normalize("NFC", raw_text)
    text = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", text)
    # Replace common punctuation with spaces while preserving date separators.
    # Slash/dot-preservation allows DD/MM/YYYY and DD.MM.YYYY dates to reach entity extraction.
    text = re.sub(r"(?<!\d)-|-(?!\d)", " ", text)
    text = re.sub(r"[?？!！,，。;；:：\"'()\[\]{}\\|@#\$%\^&\*_+~`]+", " ", text)
    cleaned = re.sub(r"\s+", " ", text).strip()

    # Lowercase ASCII parts while keeping Kannada intact
    lowered_tokens = [tok.lower() if tok.isascii() else tok for tok in cleaned.split(" ") if tok]

    normalized_tokens: list[str] = []
    stemmed_tokens: list[str] = []

    for tok in lowered_tokens:
        replaced = PHONETIC_REPLACEMENTS.get(tok, tok)
        for part in replaced.split():
            normalized_tokens.append(part)
            stem = strip_kannada_suffix(part)
            # Also check phonetic replacement after suffix stripping
            stem = PHONETIC_REPLACEMENTS.get(stem, stem)
            stemmed_tokens.append(stem)

    # Deduplicate n-grams while preserving order (combining normalized + stemmed forms)
    combined_grams: list[str] = []
    seen: set[str] = set()
    for gram in _build_ngrams(normalized_tokens, 3) + _build_ngrams(stemmed_tokens, 3):
        if gram not in seen:
            seen.add(gram)
            combined_grams.append(gram)

    return NormalizedQuery(
        raw_text=raw_text,
        cleaned_text=cleaned,
        normalized_text=" ".join(normalized_tokens),
        tokens=normalized_tokens,
        stemmed_tokens=stemmed_tokens,
        ngrams=combined_grams,
    )
