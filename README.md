# Smart Krishi Access (ಸ್ಮಾರ್ಟ್ ಕೃಷಿ ಆಕ್ಸೆಸ್)

**A Multilingual Agricultural Market Transparency and Farmer Assistance Platform** built with **Python (FastAPI)**, **SQLite**, **Rule-Based Kannada Query Understanding**, **Speech-to-Text (STT)**, and **Text-to-Speech (TTS)**.

> **Strict Architecture Guarantee:** This project uses **zero RAG, zero LLMs, zero embeddings, zero vector databases, and zero generative AI APIs**. All query understanding, entity extraction, fuzzy matching, context tracking, and response generation run locally using deterministic Python algorithms and direct parameterized SQL queries.

---

## Key Features

1. **Simple Farmer Registration & District Login (`Module A`)**: Name, 10-digit Mobile Number, and Karnataka District (no email or password). Production deployment note included for adding SMS OTP verification.
2. **District-Specific Farmer Dashboard (`Module B`)**: Personalized Kannada greeting, district-isolated daily market summary, popular crop price cards with local SVG images, highest & lowest prices, observed price movements, and quick shortcuts.
3. **Rule-Based Kannada Agricultural Assistant (`Module C`)**:
   - Kannada Unicode & suffix normalization (`ಟೊಮೇಟೊದ`, `ಶಿವಮೊಗ್ಗದಲ್ಲಿ`, Kanglish mixed queries).
   - DB-backed agricultural synonym & alias dictionary (synced automatically on admin edits).
   - Weighted scoring across **12 intents** (current price, district price, APMC price, historical price, highest/lowest price, APMC comparison, crop cultivation info, FAQs, government schemes, market info, help).
   - Pure-Python Damerau-Levenshtein + optional RapidFuzz fuzzy matcher with strict thresholds.
   - Multi-turn follow-up context (`last_crop`, `last_district`, `last_apmc`, `last_date`, `last_intent`) where explicit entities override prior context.
4. **Kannada Voice (STT + TTS) & Accessibility Mode**:
   - Browser Web Speech API (`kn-IN`) + optional local offline Vosk probe (`models/vosk-model-kn`) with Kannada agricultural post-correction preview & manual editing before sending.
   - Modular TTS (`voice/tts.py`) supporting local Windows SAPI Kannada voices, chunked Browser SpeechSynthesis (`kn-IN`) with Play/Pause/Replay/Stop, and optional cached `gTTS` fallback (explicitly labeled when online).
   - One-click **Voice Accessibility Mode** with high contrast, large Kannada text, and oversized mic/play controls.
5. **Smart APMC Price Comparison**: Min/Modal/Max comparison across APMC yards, highest/lowest highlights, spread calculation, date/unit mismatch warnings, Chart.js + offline canvas fallback charts, and transport/commission cost disclaimer.
6. **Admin Dashboard & Instant Synchronization**: Bcrypt-authenticated admin portal for managing crops, Kannada synonyms, districts, APMCs, daily prices, CSV bulk imports, FAQs, agricultural guides, government schemes, audit history, and hot SQLite backups. Admin price updates trigger in-app farmer price alerts and reflect immediately in the assistant.

---

## Windows 11 Installation & Execution

### Prerequisites
- **Python 3.12** (recommended & verified on Windows 11; Python 3.14 also works with pure-Python core stack).
- Microsoft Edge or Google Chrome (recommended for Kannada Web Speech API microphone & `kn-IN` speech output).

### Option 1: One-Click Setup & Run
1. Double-click **`setup.bat`** (creates `.venv`, verifies/installs packages from `requirements.txt`, and seeds `database/smart_krishi.db`).
2. Double-click **`run.bat`** (launches `http://127.0.0.1:8000` in your browser).

### Option 2: Manual PowerShell Commands
```powershell
python -m venv .venv --system-site-packages
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -c "from database.seed_data import seed_database; seed_database()"
.\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

> **Note on Windows Application Control:** If `pip.exe` is blocked by Windows policy on your machine, always invoke pip via `python -m pip` (already handled in `setup.bat`).

---

## Demo Credentials

- **Farmer Login (`/login`)**:
  - Demo Farmer: Name `ರಮೇಶ್ ಗೌಡ`, Mobile `9876543210`, District `Mysuru` (or register any new 10-digit mobile starting `6-9`).
- **Admin Login (`/admin/login`)**:
  - Username: `admin`
  - Initial Password: `KrishiAdmin@2026` (override via `SMART_KRISHI_ADMIN_INIT_PASS` environment variable before first DB init).

---

## College Presentation Demonstration Flow (16-Step Checklist)

1. Open Landing Page (`http://127.0.0.1:8000/`).
2. Click **Farmer Login** (`/login`) and log in as a Mysuru farmer.
3. Show the **District-Specific Farmer Dashboard** (`/dashboard`).
4. Open **Kannada Assistant** (`/assistant`) and ask: `ಇವತ್ತಿನ ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?`
5. Click the **Microphone** button and speak a Kannada question (or use suggested voice input).
6. Show the **Recognized Transcript Preview & Dictionary Corrections** (edit if needed).
7. Send and show the **Database-Driven Kannada Answer**.
8. Click **ಉತ್ತರ ಕೇಳಿ (Play)** to hear the spoken Kannada answer (test Pause/Replay/Stop).
9. Ask follow-up: `ಶಿವಮೊಗ್ಗದಲ್ಲಿ ಎಷ್ಟು?` to demonstrate context retention.
10. Open **APMC Comparison** (`/compare`) and compare Tomato across Karnataka APMCs.
11. Open **Agricultural Info** (`/agri-info`) and **Government Schemes** (`/schemes`).
12. Open **Admin Portal** (`/admin/login`) and sign in.
13. Go to **Daily Prices** (`/admin/prices`), update Tomato's modal price for Mysuru APMC.
14. Return to `/assistant` and ask `ಇವತ್ತಿನ ಟೊಮೇಟೊ ಬೆಲೆ ಎಷ್ಟು?` again.
15. Confirm the **newly updated price** is retrieved immediately without restart or retraining.
16. Toggle **Voice Accessibility Mode** (`/assistant?mode=accessibility`) to showcase large farmer-friendly controls.

---

## Running Automated Tests

```powershell
python -m pytest -v
```

---

## Troubleshooting

- **Kannada fonts look square or broken:** Windows 11 includes `Nirmala UI` natively; the app also loads `Noto Sans Kannada` when online.
- **Microphone button reports unsupported:** Use Google Chrome or Microsoft Edge on `http://127.0.0.1:8000` (localhost is treated as a secure context for microphone access).
- **Offline STT/TTS:** Install a local Vosk Kannada model at `models/vosk-model-kn` for server-side offline STT, and install the Windows 11 Kannada Speech language pack in *Settings → Time & language → Speech* for local offline SAPI TTS.
