"""Application configuration with secure local secret bootstrapping."""
from __future__ import annotations

import os
import secrets
from pathlib import Path
from functools import lru_cache
from cryptography.fernet import Fernet
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


def _ensure_local_secrets() -> None:
    """Ensure APP_SECRET_KEY and APP_ENCRYPTION_KEY exist for local runs."""
    env_local = PROJECT_ROOT / ".env.local"
    existing: dict[str, str] = {}
    if env_local.exists():
        for line in env_local.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            existing[k.strip()] = v.strip()

    changed = False
    if not os.environ.get("APP_SECRET_KEY") and not existing.get("APP_SECRET_KEY"):
        existing["APP_SECRET_KEY"] = secrets.token_urlsafe(48)
        changed = True
    if not os.environ.get("APP_ENCRYPTION_KEY") and not existing.get("APP_ENCRYPTION_KEY"):
        existing["APP_ENCRYPTION_KEY"] = Fernet.generate_key().decode("utf-8")
        changed = True

    if changed:
        lines = [f"{k}={v}" for k, v in existing.items()]
        env_local.write_text("\n".join(lines) + "\n", encoding="utf-8")
        try:
            os.chmod(env_local, 0o600)
        except OSError:
            pass

    for k, v in existing.items():
        os.environ.setdefault(k, v)


_ensure_local_secrets()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=[str(PROJECT_ROOT / ".env"), str(PROJECT_ROOT / ".env.local")],
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "SocialPilot Studio"
    APP_ENV: str = "development"
    APP_DEBUG: bool = True
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_URL: str = "http://localhost:8000"

    APP_SECRET_KEY: str = ""
    APP_ENCRYPTION_KEY: str = ""

    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'socialpilot.db').as_posix()}"

    STORAGE_ROOT: str = str(PROJECT_ROOT / "storage")
    AUTO_PUBLISHER_ROOT: str = str(PROJECT_ROOT / "storage" / "AUTO-PUBLISHER")
    PUBLIC_MEDIA_BASE_URL: str = ""

    DEFAULT_ADMIN_EMAIL: str = "admin@socialpilot.local"
    DEFAULT_ADMIN_PASSWORD: str = ""

    # OAuth / External APIs (optional env defaults; can also be managed in DB via API Config UI)
    YOUTUBE_CLIENT_ID: str = ""
    YOUTUBE_CLIENT_SECRET: str = ""
    YOUTUBE_REDIRECT_URI: str = "http://localhost:8000/api/v1/oauth/youtube/callback"

    META_APP_ID: str = ""
    META_APP_SECRET: str = ""
    META_GRAPH_API_VERSION: str = "v22.0"
    META_REDIRECT_URI: str = "http://localhost:8000/api/v1/oauth/meta/callback"

    TIKTOK_CLIENT_KEY: str = ""
    TIKTOK_CLIENT_SECRET: str = ""
    TIKTOK_REDIRECT_URI: str = "http://localhost:8000/api/v1/oauth/tiktok/callback"

    GEMINI_API_KEY: str = ""
    GEMINI_DEFAULT_MODEL: str = "gemini-2.5-flash"

    # Optional Notifications
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""

    SESSION_COOKIE_NAME: str = "sp_session"
    CSRF_COOKIE_NAME: str = "sp_csrf"
    SESSION_TTL_HOURS: int = 24 * 7
    MAX_UPLOAD_SIZE_MB: int = 2048

    @property
    def storage_path(self) -> Path:
        p = Path(self.STORAGE_ROOT)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        return p

    @property
    def auto_publisher_path(self) -> Path:
        p = Path(self.AUTO_PUBLISHER_ROOT)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        return p

    @property
    def media_dir(self) -> Path:
        return self.storage_path / "media"

    @property
    def thumbnails_dir(self) -> Path:
        return self.storage_path / "thumbnails"

    @property
    def backups_dir(self) -> Path:
        return self.storage_path / "backups"

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    for d in (
        settings.storage_path,
        settings.media_dir,
        settings.thumbnails_dir,
        settings.backups_dir,
        settings.auto_publisher_path,
    ):
        d.mkdir(parents=True, exist_ok=True)
    return settings
