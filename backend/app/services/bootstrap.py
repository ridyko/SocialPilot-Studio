"""Bootstrap initial workspaces, API config skeletons, and folder structure."""
from __future__ import annotations

from pathlib import Path
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    ApiConfiguration,
    ApplicationSetting,
    AutomationRule,
    Workspace,
)
from app.security.crypto import encrypt_secret


DEFAULT_WORKSPACES = [
    {
        "name": "BIRUNATIKA",
        "slug": "birunatika",
        "niche": "Technology, Science, Everyday Technology Facts",
        "target_audience": "Indonesia",
        "language": "Indonesian",
        "timezone": "Asia/Jakarta",
        "default_hashtags": "#teknologi #sains #faktateknologi #edukasi #birunatika",
        "default_schedule_json": {"daily_times": ["12:00", "18:30"], "days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]},
        "folder_name": "BIRUNATIKA",
    },
    {
        "name": "Bloxdayo Studio",
        "slug": "bloxdayo-studio",
        "niche": "3D Block Animation, Daily Life, Comedy",
        "target_audience": "United States",
        "language": "English",
        "timezone": "America/New_York",
        "default_hashtags": "#3danimation #blockanimation #comedy #shorts #bloxdayo",
        "default_schedule_json": {"daily_times": ["11:00", "17:00"], "days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]},
        "folder_name": "BLOXDAYO",
    },
]


def ensure_workspace_folders(folder_name: str) -> Path:
    settings = get_settings()
    base = settings.auto_publisher_path / folder_name
    for sub in ("INCOMING", "PROCESSING", "READY", "PUBLISHED", "FAILED"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    return base


def bootstrap_initial_data(db: Session) -> None:
    settings = get_settings()

    # 1. Seed initial workspaces if none exist
    existing_count = db.query(Workspace).count()
    if existing_count == 0:
        for ws_data in DEFAULT_WORKSPACES:
            ws = Workspace(**ws_data)
            db.add(ws)
            db.flush()
            folder_path = ensure_workspace_folders(ws.folder_name)
            rule = AutomationRule(
                workspace_id=ws.id,
                watch_enabled=False,
                watch_folder_path=str(folder_path),
                auto_ai_metadata=True,
                require_approval=True,
                auto_schedule=False,
                default_platforms_json=["youtube"],
            )
            db.add(rule)
        db.commit()
    else:
        for ws in db.query(Workspace).all():
            if ws.folder_name:
                ensure_workspace_folders(ws.folder_name)

    # 2. Seed API Configurations (preserving any existing user-entered values)
    provider_defaults = [
        {
            "provider": "youtube",
            "client_id": settings.YOUTUBE_CLIENT_ID,
            "client_secret": settings.YOUTUBE_CLIENT_SECRET,
            "redirect_uri": settings.YOUTUBE_REDIRECT_URI,
            "scopes": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly https://www.googleapis.com/auth/youtube.force-ssl https://www.googleapis.com/auth/yt-analytics.readonly",
            "app_review_status": "testing",
            "audit_status": "unaudited",
            "model_name": "",
        },
        {
            "provider": "meta",
            "client_id": settings.META_APP_ID,
            "client_secret": settings.META_APP_SECRET,
            "redirect_uri": settings.META_REDIRECT_URI,
            "scopes": "pages_show_list,pages_read_engagement,pages_manage_posts,read_insights,instagram_basic,instagram_content_publish,instagram_manage_insights",
            "app_review_status": "development",
            "audit_status": "not_submitted",
            "model_name": "",
            "extra_config_json": {"graph_api_version": settings.META_GRAPH_API_VERSION},
        },
        {
            "provider": "tiktok",
            "client_id": settings.TIKTOK_CLIENT_KEY,
            "client_secret": settings.TIKTOK_CLIENT_SECRET,
            "redirect_uri": settings.TIKTOK_REDIRECT_URI,
            "scopes": "user.info.basic,video.upload,video.publish",
            "app_review_status": "sandbox",
            "audit_status": "unaudited",
            "model_name": "",
        },
        {
            "provider": "gemini",
            "client_id": "gemini-api",
            "client_secret": settings.GEMINI_API_KEY,
            "redirect_uri": "",
            "scopes": "generativelanguage",
            "app_review_status": "ready",
            "audit_status": "not_applicable",
            "model_name": settings.GEMINI_DEFAULT_MODEL,
        },
    ]

    for item in provider_defaults:
        existing = db.query(ApiConfiguration).filter(ApiConfiguration.provider == item["provider"]).first()
        if not existing:
            cfg = ApiConfiguration(
                provider=item["provider"],
                client_id=item["client_id"],
                client_secret_enc=encrypt_secret(item["client_secret"]) if item["client_secret"] else None,
                redirect_uri=item["redirect_uri"],
                scopes=item["scopes"],
                app_review_status=item["app_review_status"],
                audit_status=item["audit_status"],
                model_name=item["model_name"],
                extra_config_json=item.get("extra_config_json", {}),
            )
            db.add(cfg)

    # 3. Seed global settings
    default_settings = [
        ("public_media_base_url", settings.PUBLIC_MEDIA_BASE_URL, False, "Public HTTPS base URL for Meta URL-based media fetch (jangan gunakan localhost)."),
        ("max_concurrent_uploads", "2", False, "Maximum parallel background upload workers."),
        ("telegram_bot_token", settings.TELEGRAM_BOT_TOKEN, True, "Optional Telegram Bot Token for notifications."),
        ("telegram_chat_id", settings.TELEGRAM_CHAT_ID, False, "Optional Telegram Chat ID."),
        ("smtp_host", settings.SMTP_HOST, False, "Optional SMTP server host."),
        ("smtp_port", str(settings.SMTP_PORT), False, "Optional SMTP server port."),
        ("smtp_user", settings.SMTP_USER, False, "Optional SMTP username."),
        ("smtp_password", settings.SMTP_PASSWORD, True, "Optional SMTP password."),
        ("smtp_from", settings.SMTP_FROM, False, "Optional SMTP sender email."),
    ]
    for key, val, is_secret, desc in default_settings:
        if not db.query(ApplicationSetting).filter(ApplicationSetting.key == key).first():
            stored = encrypt_secret(val) if (is_secret and val) else val
            db.add(ApplicationSetting(key=key, value=stored or "", is_secret=is_secret, description=desc))

    db.commit()
