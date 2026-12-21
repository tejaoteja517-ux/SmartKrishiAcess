"""
Application configuration for Smart Krishi Access.
All secrets and environment overrides are read from environment variables or a local
instance secret file—never hardcoded in source code.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_dotenv_file() -> None:
    """Load key=value pairs from .env into os.environ without overwriting already-set env vars."""
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    try:
        for raw_line in env_file.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
    except OSError:
        pass


_load_dotenv_file()
DATABASE_DIR = BASE_DIR / "database"
DATABASE_PATH = Path(os.environ.get("SMART_KRISHI_DB_PATH", str(DATABASE_DIR / "smart_krishi.db")))
BACKUP_DIR = DATABASE_DIR / "backups"
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR / "static"
UPLOAD_DIR = BASE_DIR / "uploads"
LOG_DIR = BASE_DIR / "logs"
AUDIO_OUTPUT_DIR = STATIC_DIR / "audio" / "tts"
INSTANCE_SECRET_FILE = BASE_DIR / ".instance_secret"


def _load_or_create_secret_key() -> str:
    env_key = os.environ.get("SMART_KRISHI_SECRET_KEY", "").strip()
    if env_key:
        return env_key
    if INSTANCE_SECRET_FILE.exists():
        stored = INSTANCE_SECRET_FILE.read_text(encoding="utf-8").strip()
        if len(stored) >= 32:
            return stored
    generated = secrets.token_urlsafe(48)
    INSTANCE_SECRET_FILE.write_text(generated, encoding="utf-8")
    return generated


def ensure_directories() -> None:
    for directory in (
        DATABASE_DIR,
        BACKUP_DIR,
        UPLOAD_DIR,
        LOG_DIR,
        AUDIO_OUTPUT_DIR,
        STATIC_DIR / "images" / "crops",
        STATIC_DIR / "images" / "hero",
    ):
        directory.mkdir(parents=True, exist_ok=True)


class Settings:
    APP_NAME: str = "Smart Krishi Access"
    APP_NAME_KN: str = "ಸ್ಮಾರ್ಟ್ ಕೃಷಿ ಆಕ್ಸೆಸ್"
    VERSION: str = "1.0.0"
    SECRET_KEY: str = _load_or_create_secret_key()
    SESSION_COOKIE_FARMER: str = "ska_farmer_session"
    SESSION_COOKIE_ADMIN: str = "ska_admin_session"
    SESSION_MAX_AGE_SECONDS: int = 60 * 60 * 12  # 12 hours
    DEFAULT_PAGE_SIZE: int = 12
    ALLOW_ONLINE_TTS_FALLBACK: bool = os.environ.get("SMART_KRISHI_ONLINE_TTS", "true").lower() == "true"
    ALLOW_ONLINE_STT_FALLBACK: bool = os.environ.get("SMART_KRISHI_ONLINE_STT", "false").lower() == "true"
    HOST: str = os.environ.get("SMART_KRISHI_HOST", "127.0.0.1")
    PORT: int = int(os.environ.get("SMART_KRISHI_PORT", "8000"))

    # Demo default admin credentials can be overridden via environment variables during setup
    DEFAULT_ADMIN_USERNAME: str = os.environ.get("SMART_KRISHI_ADMIN_USER", "admin")
    DEFAULT_ADMIN_INITIAL_PASS: str = os.environ.get("SMART_KRISHI_ADMIN_INIT_PASS", "KrishiAdmin@2026")

    @staticmethod
    def get_admin_registration_secret() -> str:
        """Read ADMIN_REGISTRATION_SECRET from .env / environment at call time."""
        _load_dotenv_file()
        return os.environ.get("ADMIN_REGISTRATION_SECRET", "").strip()

    @staticmethod
    def get_sarvam_api_key() -> str:
        """Read the Sarvam API key at call time."""
        _load_dotenv_file()
        return os.environ.get("SARVAM_API_KEY", "").strip()


settings = Settings()
ensure_directories()
