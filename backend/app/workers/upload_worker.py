"""Persistent Upload Queue Worker with crash recovery, exponential backoff, duplicate pre-check, and real API uploads."""
from __future__ import annotations

import logging
import shutil
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.integrations.facebook import client as fb_client
from app.integrations.instagram import client as ig_client
from app.integrations.tiktok import client as tt_client
from app.integrations.youtube import client as yt_client
from app.models import (
    ApiConfiguration,
    ApplicationSetting,
    MediaFile,
    OAuthToken,
    Post,
    PostPlatform,
    PublishResult,
    SocialAccount,
    UploadAttempt,
    UploadJob,
)
from app.security.crypto import decrypt_secret, encrypt_secret
from app.services.notifications import create_notification

logger = logging.getLogger("socialpilot.worker")


def _as_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class UploadQueueWorker:
    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._paused = False
        self._thread: Optional[threading.Thread] = None

    @property
    def is_paused(self) -> bool:
        return self._paused

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._recover_crashed_jobs()
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="upload-queue-worker", daemon=True)
        self._thread.start()
        logger.info("UploadQueueWorker started.")

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5.0)
        logger.info("UploadQueueWorker stopped.")

    def _recover_crashed_jobs(self) -> None:
        """Crash recovery: jobs interrupted mid-flight are moved back to Queued for safe pre-checked retry."""
        db = SessionLocal()
        try:
            in_flight = (
                db.query(UploadJob)
                .filter(UploadJob.status.in_(["Validating", "Processing", "Uploading"]))
                .all()
            )
            for job in in_flight:
                job.status = "Queued"
                job.error_message = "Dipulihkan setelah aplikasi restart; akan memeriksa status platform sebelum retry."
            if in_flight:
                db.commit()
                logger.info("Recovered %d interrupted upload jobs.", len(in_flight))
        finally:
            db.close()

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            if not self._paused:
                try:
                    self._process_next_job()
                except Exception as exc:
                    logger.exception("Unexpected worker error: %s", exc)
            self._stop_event.wait(3.0)

    def _process_next_job(self) -> None:
        db = SessionLocal()
        try:
            now = datetime.now(timezone.utc)
            job = (
                db.query(UploadJob)
                .filter(
                    UploadJob.status == "Queued",
                    (UploadJob.next_retry_at.is_(None)) | (UploadJob.next_retry_at <= now),
                )
                .order_by(UploadJob.created_at.asc())
                .first()
            )
            if not job:
                return
            self.execute_job(db, job)
        finally:
            db.close()

    def _ensure_fresh_access_token(self, db: Session, account: SocialAccount) -> str:
        tok: Optional[OAuthToken] = account.oauth_token
        if not tok:
            raise RuntimeError(f"Akun {account.display_name} belum memiliki OAuth token. Silakan hubungkan ulang.")

        access_token = decrypt_secret(tok.access_token_enc)
        refresh_token = decrypt_secret(tok.refresh_token_enc)
        if not access_token:
            raise RuntimeError("Gagal mendekripsi access token. Periksa APP_ENCRYPTION_KEY.")

        now = datetime.now(timezone.utc)
        expires_at = tok.expires_at
        if expires_at and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        if expires_at and expires_at <= now + timedelta(minutes=5):
            if not refresh_token:
                account.connection_status = "expired"
                db.commit()
                create_notification(
                    db,
                    notification_type="token_expired",
                    severity="error",
                    title=f"Token {account.platform.title()} kedaluwarsa",
                    message=f"Access token akun {account.display_name} telah kedaluwarsa. Silakan reconnect akun.",
                    workspace_id=account.workspace_id,
                )
                raise RuntimeError("Access token kedaluwarsa dan tidak ada refresh token.")

            provider_key = "meta" if account.platform in {"instagram", "facebook"} else account.platform
            cfg = db.query(ApiConfiguration).filter(ApiConfiguration.provider == provider_key).first()
            if not cfg or not cfg.client_id or not cfg.client_secret_enc:
                raise RuntimeError(f"Konfigurasi API {provider_key} belum lengkap untuk refresh token.")
            secret = decrypt_secret(cfg.client_secret_enc) or ""

            if account.platform == "youtube":
                refreshed = yt_client.refresh_access_token(cfg.client_id, secret, refresh_token)
            elif account.platform == "tiktok":
                refreshed = tt_client.refresh_tiktok_token(cfg.client_id, secret, refresh_token)
            else:
                raise RuntimeError(f"Refresh otomatis tidak didukung untuk platform {account.platform}; silakan reconnect.")

            access_token = refreshed["access_token"]
            tok.access_token_enc = encrypt_secret(access_token) or tok.access_token_enc
            if refreshed.get("refresh_token"):
                tok.refresh_token_enc = encrypt_secret(refreshed["refresh_token"])
            tok.expires_at = refreshed.get("expires_at")
            tok.last_refreshed_at = now
            account.connection_status = "connected"
            db.commit()

        return access_token

    def _move_watcher_file(self, media: MediaFile, target_stage: str) -> None:
        """Move Folder Watcher file between READY -> PUBLISHED/FAILED without ever deleting it."""
        if media.source_type != "folder_watcher" or not media.source_folder_path:
            return
        src = Path(media.source_folder_path)
        if not src.exists():
            return
        # Expect .../AUTO-PUBLISHER/<WORKSPACE>/<STAGE>/<filename>
        parent_stage = src.parent
        ws_dir = parent_stage.parent
        dest_dir = ws_dir / target_stage
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src.name
        if src.resolve() != dest.resolve():
            try:
                shutil.move(str(src), str(dest))
                media.source_folder_path = str(dest)
            except Exception as exc:
                logger.warning("Failed moving watcher file to %s: %s", target_stage, exc)

    def execute_job(self, db: Session, job: UploadJob) -> None:
        pp: Optional[PostPlatform] = db.query(PostPlatform).filter(PostPlatform.id == job.post_platform_id).first()
        if not pp:
            job.status = "Failed"
            job.error_message = "Target PostPlatform tidak ditemukan."
            db.commit()
            return

        post: Optional[Post] = db.query(Post).filter(Post.id == pp.post_id).first()
        media: Optional[MediaFile] = db.query(MediaFile).filter(MediaFile.id == post.media_file_id).first() if post and post.media_file_id else None
        account: Optional[SocialAccount] = db.query(SocialAccount).filter(SocialAccount.id == pp.social_account_id).first() if pp.social_account_id else None

        # Pre-check duplicate publication before retry!
        existing_pub = (
            db.query(PublishResult)
            .filter(PublishResult.post_platform_id == pp.id, PublishResult.external_post_id != "")
            .first()
        )
        if existing_pub:
            job.status = "Published"
            pp.status = "Published"
            job.progress_pct = 100.0
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
            return

        attempt = UploadAttempt(
            upload_job_id=job.id,
            attempt_number=job.retry_count + 1,
            started_at=datetime.now(timezone.utc),
            status="running",
        )
        db.add(attempt)
        job.status = "Validating"
        job.started_at = datetime.now(timezone.utc)
        pp.status = "Validating"
        db.commit()

        def update_progress(pct: float) -> None:
            job.progress_pct = pct
            db.commit()

        try:
            if not media or not Path(media.file_path).exists():
                raise FileNotFoundError("File media tidak ditemukan di penyimpanan lokal.")
            if not account:
                raise RuntimeError(f"Akun {pp.platform} belum dipilih untuk target publikasi ini.")
            if not pp.user_consent_confirmed:
                job.status = "Awaiting Approval"
                pp.status = "Awaiting Approval"
                attempt.status = "blocked"
                attempt.finished_at = datetime.now(timezone.utc)
                attempt.error_detail = "Membutuhkan review & persetujuan pengguna sebelum publikasi."
                db.commit()
                create_notification(
                    db,
                    notification_type="approval_required",
                    severity="warning",
                    title="Konten membutuhkan persetujuan",
                    message=f"Post '{post.title if post else pp.title}' untuk {pp.platform} menunggu persetujuan.",
                    workspace_id=job.workspace_id,
                    related_entity_type="post",
                    related_entity_id=post.id if post else None,
                )
                return

            # TikTok Manual Publishing Fallback check
            if pp.platform == "tiktok" and pp.tiktok_publish_mode == "manual":
                job.status = "Awaiting Manual Publishing"
                pp.status = "Awaiting Manual Publishing"
                attempt.status = "manual_required"
                attempt.finished_at = datetime.now(timezone.utc)
                attempt.response_summary = "Ditandai membutuhkan publikasi manual sesuai pengaturan/status audit TikTok."
                db.commit()
                create_notification(
                    db,
                    notification_type="manual_publishing_required",
                    severity="warning",
                    title="TikTok membutuhkan publikasi manual",
                    message=f"Konten '{pp.title or media.original_filename}' siap untuk dipublikasikan manual di aplikasi TikTok.",
                    workspace_id=job.workspace_id,
                    related_entity_type="upload_job",
                    related_entity_id=job.id,
                )
                return

            access_token = self._ensure_fresh_access_token(db, account)
            video_path = Path(media.file_path)

            job.status = "Uploading"
            pp.status = "Uploading"
            db.commit()

            # Execute official platform upload
            if pp.platform == "youtube":
                publish_at_iso = None
                sched_utc = _as_utc(pp.scheduled_at)
                if sched_utc and sched_utc > datetime.now(timezone.utc) + timedelta(minutes=2):
                    publish_at_iso = sched_utc.isoformat().replace("+00:00", "Z")

                desc_full = f"{pp.description}\n\n{pp.hashtags}".strip()
                res = yt_client.resumable_upload_video(
                    access_token=access_token,
                    video_path=video_path,
                    title=pp.title or (post.title if post else media.original_filename),
                    description=desc_full,
                    tags=pp.tags_json or [],
                    category_id=pp.category_id or "22",
                    privacy_status=pp.privacy_status or "private",
                    made_for_kids=pp.made_for_kids,
                    publish_at_iso=publish_at_iso,
                    progress_callback=update_progress,
                    existing_session_uri=job.external_session_uri,
                )
                job.external_session_uri = res.get("session_uri")
                notices = [res.get("notice", "")] if res.get("notice") else []
                if pp.custom_thumbnail_path and res.get("video_id"):
                    thumb_ok, thumb_msg = yt_client.upload_thumbnail_detail(
                        access_token, res["video_id"], Path(pp.custom_thumbnail_path)
                    )
                    if not thumb_ok:
                        notices.append(f"Thumbnail gagal dipasang: {thumb_msg}")
                if pp.playlist_id and res.get("video_id"):
                    yt_client.add_video_to_playlist(access_token, pp.playlist_id, res["video_id"])

                pub = PublishResult(
                    post_platform_id=pp.id,
                    platform="youtube",
                    external_post_id=res["video_id"],
                    external_url=res["video_url"],
                    actual_privacy_status=res["actual_privacy_status"],
                    publish_state="published",
                    platform_notice=" | ".join(n for n in notices if n),
                    raw_metadata_json=res.get("raw", {}),
                    published_at=datetime.now(timezone.utc),
                )
                db.add(pub)

            elif pp.platform == "instagram":
                meta_cfg = db.query(ApiConfiguration).filter(ApiConfiguration.provider == "meta").first()
                gver = (meta_cfg.extra_config_json or {}).get("graph_api_version", "v22.0") if meta_cfg else "v22.0"
                caption_full = f"{pp.caption or pp.description}\n\n{pp.hashtags}".strip()

                if media.media_kind == "image":
                    pub_base = db.query(ApplicationSetting).filter(ApplicationSetting.key == "public_media_base_url").first()
                    base_url = (pub_base.value if pub_base else "").rstrip("/")
                    public_url = f"{base_url}/{media.stored_filename}" if base_url else ""
                    container_id = ig_client.create_url_media_container(
                        access_token=access_token,
                        ig_user_id=account.external_account_id,
                        media_type="IMAGE",
                        public_media_url=public_url,
                        caption=caption_full,
                        graph_version=gver,
                    )
                else:
                    up = ig_client.create_resumable_reels_container_and_upload(
                        access_token=access_token,
                        ig_user_id=account.external_account_id,
                        video_path=video_path,
                        caption=caption_full,
                        graph_version=gver,
                        progress_callback=update_progress,
                    )
                    container_id = up["container_id"]

                job.external_container_id = container_id
                job.status = "Awaiting Platform Processing"
                pp.status = "Awaiting Platform Processing"
                db.commit()

                ig_client.poll_container_status(access_token, container_id, graph_version=gver)
                pub_res = ig_client.publish_container(access_token, account.external_account_id, container_id, graph_version=gver)
                pub = PublishResult(
                    post_platform_id=pp.id,
                    platform="instagram",
                    external_post_id=pub_res["media_id"],
                    external_url=pub_res["permalink"],
                    actual_privacy_status="public",
                    publish_state="published",
                    raw_metadata_json=pub_res,
                    published_at=datetime.now(timezone.utc),
                )
                db.add(pub)

            elif pp.platform == "facebook":
                meta_cfg = db.query(ApiConfiguration).filter(ApiConfiguration.provider == "meta").first()
                gver = (meta_cfg.extra_config_json or {}).get("graph_api_version", "v22.0") if meta_cfg else "v22.0"
                desc_full = f"{pp.caption or pp.description}\n\n{pp.hashtags}".strip()
                sched_ts = None
                fb_sched_utc = _as_utc(pp.scheduled_at)
                if fb_sched_utc and fb_sched_utc > datetime.now(timezone.utc) + timedelta(minutes=11):
                    sched_ts = int(fb_sched_utc.timestamp())

                if pp.content_format == "reel" or media.aspect_ratio == "9:16":
                    fb_res = fb_client.publish_facebook_reel(
                        page_access_token=access_token,
                        page_id=account.external_account_id,
                        video_path=video_path,
                        description=desc_full,
                        scheduled_unix_ts=sched_ts,
                        graph_version=gver,
                        progress_callback=update_progress,
                    )
                else:
                    fb_res = fb_client.publish_facebook_video(
                        page_access_token=access_token,
                        page_id=account.external_account_id,
                        video_path=video_path,
                        title=pp.title or media.original_filename,
                        description=desc_full,
                        scheduled_unix_ts=sched_ts,
                        graph_version=gver,
                    )
                pub = PublishResult(
                    post_platform_id=pp.id,
                    platform="facebook",
                    external_post_id=fb_res["video_id"],
                    external_url=fb_res["post_url"],
                    actual_privacy_status="public",
                    publish_state=fb_res["state"].lower(),
                    raw_metadata_json=fb_res.get("raw", {}),
                    published_at=datetime.now(timezone.utc),
                )
                db.add(pub)

            elif pp.platform == "tiktok":
                # Mandatory creator_info query before Direct Post
                if pp.tiktok_publish_mode == "direct":
                    creator_info = tt_client.query_creator_info(access_token)
                    allowed_priv = creator_info.get("privacy_level_options", [])
                    if allowed_priv and pp.privacy_status not in allowed_priv:
                        raise RuntimeError(
                            f"Privacy '{pp.privacy_status}' tidak diizinkan oleh akun TikTok ini. Opsi valid: {allowed_priv}."
                        )

                caption_full = f"{pp.caption or pp.title}\n{pp.hashtags}".strip()
                commercial = pp.commercial_content_json or {}
                tt_res = tt_client.upload_video_to_tiktok(
                    access_token=access_token,
                    video_path=video_path,
                    mode=pp.tiktok_publish_mode or "inbox",
                    title=caption_full,
                    privacy_level=pp.privacy_status or "SELF_ONLY",
                    disable_comment=not pp.allow_comments,
                    disable_duet=not pp.allow_duet,
                    disable_stitch=not pp.allow_stitch,
                    brand_content_toggle=bool(commercial.get("branded_content", False)),
                    brand_organic_toggle=bool(commercial.get("your_brand", False)),
                    progress_callback=update_progress,
                )
                job.external_container_id = tt_res["publish_id"]
                status_info = tt_client.fetch_publish_status(access_token, tt_res["publish_id"])
                pub_state = "inbox_draft" if pp.tiktok_publish_mode == "inbox" else "published"
                notice = (
                    "Video dikirim ke TikTok Inbox (Draft). Selesaikan publikasi akhir di aplikasi TikTok."
                    if pp.tiktok_publish_mode == "inbox"
                    else ""
                )
                pub = PublishResult(
                    post_platform_id=pp.id,
                    platform="tiktok",
                    external_post_id=tt_res["publish_id"],
                    external_url="",
                    actual_privacy_status=pp.privacy_status or "SELF_ONLY",
                    publish_state=pub_state,
                    platform_notice=notice,
                    raw_metadata_json=status_info,
                    published_at=datetime.now(timezone.utc),
                )
                db.add(pub)
            else:
                raise RuntimeError(f"Platform tidak didukung: {pp.platform}")

            # Mark completed
            job.status = "Awaiting Manual Publishing" if (pp.platform == "tiktok" and pp.tiktok_publish_mode == "inbox") else "Published"
            pp.status = job.status
            job.progress_pct = 100.0
            job.completed_at = datetime.now(timezone.utc)
            job.error_code = None
            job.error_message = None
            attempt.status = "succeeded"
            attempt.finished_at = datetime.now(timezone.utc)
            attempt.response_summary = f"Berhasil diproses ke {pp.platform}."

            self._move_watcher_file(media, "PUBLISHED")
            if post:
                post.status = job.status
            db.commit()

            create_notification(
                db,
                notification_type="upload_succeeded",
                severity="success",
                title=f"Upload {pp.platform.title()} berhasil",
                message=f"Konten '{pp.title or media.original_filename}' berhasil diproses ke {pp.platform.title()}.",
                workspace_id=job.workspace_id,
                related_entity_type="upload_job",
                related_entity_id=job.id,
            )

        except Exception as exc:
            err_msg = str(exc)
            logger.error("Upload job %d failed: %s", job.id, err_msg)
            attempt.status = "failed"
            attempt.finished_at = datetime.now(timezone.utc)
            attempt.error_detail = err_msg[:1500]

            job.retry_count += 1
            job.error_message = err_msg[:1500]
            if job.retry_count < job.max_retries and "localhost" not in err_msg.lower() and "belum dipilih" not in err_msg.lower():
                # Exponential backoff: 60s, 180s, 540s
                delay_sec = 60 * (3 ** (job.retry_count - 1))
                job.status = "Queued"
                job.next_retry_at = datetime.now(timezone.utc) + timedelta(seconds=delay_sec)
                pp.status = "Queued"
            else:
                job.status = "Failed"
                pp.status = "Failed"
                if media:
                    self._move_watcher_file(media, "FAILED")
                create_notification(
                    db,
                    notification_type="upload_failed",
                    severity="error",
                    title=f"Upload {pp.platform.title()} gagal",
                    message=err_msg[:350],
                    workspace_id=job.workspace_id,
                    related_entity_type="upload_job",
                    related_entity_id=job.id,
                )
            db.commit()


upload_worker = UploadQueueWorker()
