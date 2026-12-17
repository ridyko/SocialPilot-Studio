"""SQLAlchemy ORM models for SocialPilot Studio (17 core tables)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    JSON,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


# 1. users
class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    username: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="admin", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    session_nonce: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    api_token_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


# 2. workspaces
class Workspace(Base, TimestampMixin):
    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    niche: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    target_audience: Mapped[str] = mapped_column(String(120), default="Global", nullable=False)
    language: Mapped[str] = mapped_column(String(64), default="English", nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Jakarta", nullable=False)
    default_hashtags: Mapped[str] = mapped_column(Text, default="", nullable=False)
    default_schedule_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    folder_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    social_accounts: Mapped[list["SocialAccount"]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )
    media_files: Mapped[list["MediaFile"]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )
    posts: Mapped[list["Post"]] = relationship(back_populates="workspace", cascade="all, delete-orphan")


# 3. social_accounts
class SocialAccount(Base, TimestampMixin):
    __tablename__ = "social_accounts"
    __table_args__ = (
        UniqueConstraint("workspace_id", "platform", "external_account_id", name="uq_ws_platform_ext"),
        Index("ix_social_accounts_ws_platform", "workspace_id", "platform"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    platform: Mapped[str] = mapped_column(String(32), index=True, nullable=False)  # youtube, instagram, tiktok, facebook
    external_account_id: Mapped[str] = mapped_column(String(255), nullable=False)
    username: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    avatar_url: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    account_type: Mapped[str] = mapped_column(String(64), default="standard", nullable=False)
    connection_status: Mapped[str] = mapped_column(String(32), default="connected", nullable=False)  # connected, expired, disconnected, error
    eligibility_status: Mapped[str] = mapped_column(String(64), default="unknown", nullable=False)
    audit_status: Mapped[str] = mapped_column(String(64), default="unaudited", nullable=False)
    capabilities_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    quota_info_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    workspace: Mapped["Workspace"] = relationship(back_populates="social_accounts")
    oauth_token: Mapped[Optional["OAuthToken"]] = relationship(
        back_populates="social_account", uselist=False, cascade="all, delete-orphan"
    )


# 4. oauth_tokens
class OAuthToken(Base, TimestampMixin):
    __tablename__ = "oauth_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    social_account_id: Mapped[int] = mapped_column(
        ForeignKey("social_accounts.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    access_token_enc: Mapped[str] = mapped_column(Text, nullable=False)
    refresh_token_enc: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    token_type: Mapped[str] = mapped_column(String(32), default="Bearer", nullable=False)
    scopes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    refresh_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_refreshed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    extra_data_enc: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    social_account: Mapped["SocialAccount"] = relationship(back_populates="oauth_token")


# 5. media_files
class MediaFile(Base, TimestampMixin):
    __tablename__ = "media_files"
    __table_args__ = (Index("ix_media_files_ws_hash", "workspace_id", "sha256_hash"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(300), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(300), nullable=False)
    file_path: Mapped[str] = mapped_column(String(600), nullable=False)
    thumbnail_path: Mapped[Optional[str]] = mapped_column(String(600), nullable=True)
    sha256_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), default="video/mp4", nullable=False)
    media_kind: Mapped[str] = mapped_column(String(32), default="video", nullable=False)  # video, image
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_sec: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    aspect_ratio: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)  # 9:16, 16:9, 1:1
    video_codec: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    audio_codec: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    fps: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    validation_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)  # valid, warning, invalid
    validation_notes_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)  # manual, folder_watcher
    source_folder_path: Mapped[Optional[str]] = mapped_column(String(600), nullable=True)

    workspace: Mapped["Workspace"] = relationship(back_populates="media_files")


# 6. posts
class Post(Base, TimestampMixin):
    __tablename__ = "posts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    media_file_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("media_files.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    transcript: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[str] = mapped_column(String(48), default="Draft", nullable=False, index=True)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    approved_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    workspace: Mapped["Workspace"] = relationship(back_populates="posts")
    media_file: Mapped[Optional["MediaFile"]] = relationship()
    platforms: Mapped[list["PostPlatform"]] = relationship(
        back_populates="post", cascade="all, delete-orphan"
    )


# 7. post_platforms
class PostPlatform(Base, TimestampMixin):
    __tablename__ = "post_platforms"
    __table_args__ = (Index("ix_post_platforms_post_platform", "post_id", "platform"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"), nullable=False)
    social_account_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("social_accounts.id", ondelete="SET NULL"), nullable=True
    )
    platform: Mapped[str] = mapped_column(String(32), nullable=False)  # youtube, instagram, tiktok, facebook
    content_format: Mapped[str] = mapped_column(String(32), default="video", nullable=False)  # short, reel, video, photo
    title: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    caption: Mapped[str] = mapped_column(Text, default="", nullable=False)
    hashtags: Mapped[str] = mapped_column(Text, default="", nullable=False)
    tags_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    category_id: Mapped[str] = mapped_column(String(32), default="22", nullable=False)
    privacy_status: Mapped[str] = mapped_column(String(48), default="private", nullable=False)
    made_for_kids: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    playlist_id: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    allow_comments: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    allow_duet: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    allow_stitch: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    tiktok_publish_mode: Mapped[str] = mapped_column(String(32), default="inbox", nullable=False)  # direct, inbox, manual
    commercial_content_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    custom_thumbnail_path: Mapped[Optional[str]] = mapped_column(String(600), nullable=True)
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Jakarta", nullable=False)
    status: Mapped[str] = mapped_column(String(48), default="Draft", nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    user_consent_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    post: Mapped["Post"] = relationship(back_populates="platforms")
    social_account: Mapped[Optional["SocialAccount"]] = relationship()
    upload_jobs: Mapped[list["UploadJob"]] = relationship(
        back_populates="post_platform", cascade="all, delete-orphan"
    )
    publish_results: Mapped[list["PublishResult"]] = relationship(
        back_populates="post_platform", cascade="all, delete-orphan"
    )


# 8. schedules
class Schedule(Base, TimestampMixin):
    __tablename__ = "schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(32), default="all", nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    frequency: Mapped[str] = mapped_column(String(32), default="daily", nullable=False)  # daily, weekly, monthly, custom
    cron_expression: Mapped[str] = mapped_column(String(120), default="0 18 * * *", nullable=False)
    time_of_day: Mapped[str] = mapped_column(String(16), default="18:00", nullable=False)
    days_of_week_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Jakarta", nullable=False)
    is_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    next_run_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


# 9. upload_jobs
class UploadJob(Base, TimestampMixin):
    __tablename__ = "upload_jobs"
    __table_args__ = (
        Index("ix_upload_jobs_status_sched", "status", "scheduled_for"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    post_platform_id: Mapped[int] = mapped_column(
        ForeignKey("post_platforms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(48), default="Queued", nullable=False, index=True)
    progress_pct: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_retries: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    scheduled_for: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    next_retry_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    external_session_uri: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    external_container_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    post_platform: Mapped["PostPlatform"] = relationship(back_populates="upload_jobs")
    attempts: Mapped[list["UploadAttempt"]] = relationship(
        back_populates="upload_job", cascade="all, delete-orphan"
    )


# 10. upload_attempts
class UploadAttempt(Base, TimestampMixin):
    __tablename__ = "upload_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    upload_job_id: Mapped[int] = mapped_column(
        ForeignKey("upload_jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    http_status: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="running", nullable=False)
    response_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    error_detail: Mapped[str] = mapped_column(Text, default="", nullable=False)

    upload_job: Mapped["UploadJob"] = relationship(back_populates="attempts")


# 11. publish_results
class PublishResult(Base, TimestampMixin):
    __tablename__ = "publish_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    post_platform_id: Mapped[int] = mapped_column(
        ForeignKey("post_platforms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    external_post_id: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    external_url: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    actual_privacy_status: Mapped[str] = mapped_column(String(64), default="unknown", nullable=False)
    publish_state: Mapped[str] = mapped_column(String(64), default="published", nullable=False)
    platform_notice: Mapped[str] = mapped_column(Text, default="", nullable=False)
    raw_metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    post_platform: Mapped["PostPlatform"] = relationship(back_populates="publish_results")


# 12. analytics_snapshots
class AnalyticsSnapshot(Base, TimestampMixin):
    __tablename__ = "analytics_snapshots"
    __table_args__ = (Index("ix_analytics_ws_platform_date", "workspace_id", "platform", "snapshot_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False)
    social_account_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("social_accounts.id", ondelete="SET NULL"), nullable=True
    )
    platform: Mapped[str] = mapped_column(String(32), nullable=False)
    snapshot_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    views: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    likes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    comments: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    shares: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    subscribers_or_followers: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    engagement_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    data_available: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    unavailability_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    raw_metrics_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


# 13. automation_rules
class AutomationRule(Base, TimestampMixin):
    __tablename__ = "automation_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    watch_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    watch_folder_path: Mapped[str] = mapped_column(String(600), default="", nullable=False)
    auto_ai_metadata: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    require_approval: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_schedule: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_platforms_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    last_scan_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


# 14. notifications
class Notification(Base, TimestampMixin):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workspace_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=True, index=True
    )
    notification_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(16), default="info", nullable=False)  # info, success, warning, error
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    related_entity_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    related_entity_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)


# 15. api_configurations
class ApiConfiguration(Base, TimestampMixin):
    __tablename__ = "api_configurations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    provider: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)  # youtube, meta, tiktok, gemini
    client_id: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    client_secret_enc: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    redirect_uri: Mapped[str] = mapped_column(String(512), default="", nullable=False)
    scopes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    app_review_status: Mapped[str] = mapped_column(String(64), default="not_submitted", nullable=False)
    audit_status: Mapped[str] = mapped_column(String(64), default="unaudited", nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    extra_config_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    last_tested_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_test_status: Mapped[str] = mapped_column(String(32), default="untested", nullable=False)
    last_test_message: Mapped[str] = mapped_column(Text, default="", nullable=False)


# 16. audit_logs
class AuditLog(Base, TimestampMixin):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    workspace_id: Mapped[Optional[int]] = mapped_column(ForeignKey("workspaces.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    entity_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ip_address: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    details_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


# 17. application_settings
class ApplicationSetting(Base, TimestampMixin):
    __tablename__ = "application_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    key: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    value: Mapped[str] = mapped_column(Text, default="", nullable=False)
    is_secret: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    description: Mapped[str] = mapped_column(String(300), default="", nullable=False)
