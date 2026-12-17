"""Persistent APScheduler manager with timezone/DST handling and missed-schedule detection."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.background import BackgroundScheduler

from app.database import SessionLocal
from app.models import OAuthToken, PostPlatform, SocialAccount, UploadJob
from app.services.notifications import create_notification

logger = logging.getLogger("socialpilot.scheduler")


class SchedulerManager:
    def __init__(self) -> None:
        self._scheduler = BackgroundScheduler(timezone="UTC")
        self._started = False

    def start(self) -> None:
        if self._started:
            return
        self._scheduler.add_job(
            self.dispatch_due_jobs,
            trigger="interval",
            seconds=15,
            id="dispatch_due_jobs",
            replace_existing=True,
            max_instances=1,
        )
        self._scheduler.add_job(
            self.check_expiring_tokens,
            trigger="interval",
            minutes=30,
            id="check_expiring_tokens",
            replace_existing=True,
            max_instances=1,
        )
        self._scheduler.start()
        self._started = True
        logger.info("Persistent SchedulerManager started.")

    def stop(self) -> None:
        if self._started:
            self._scheduler.shutdown(wait=False)
            self._started = False
            logger.info("SchedulerManager stopped.")

    def dispatch_due_jobs(self) -> int:
        """Promote due Scheduled jobs to Queued; alert on missed schedules (>15 min overdue)."""
        db = SessionLocal()
        promoted = 0
        try:
            now = datetime.now(timezone.utc)
            due_jobs = (
                db.query(UploadJob)
                .filter(UploadJob.status == "Scheduled", UploadJob.scheduled_for <= now)
                .order_by(UploadJob.scheduled_for.asc())
                .all()
            )
            for job in due_jobs:
                sched = job.scheduled_for
                if sched and sched.tzinfo is None:
                    sched = sched.replace(tzinfo=timezone.utc)
                if sched and (now - sched) > timedelta(minutes=15):
                    create_notification(
                        db,
                        notification_type="missed_schedule",
                        severity="warning",
                        title="Jadwal publikasi sempat terlewat",
                        message=(
                            f"Job #{job.id} dijadwalkan pada {sched.isoformat()} namun baru diproses sekarang "
                            "(kemungkinan backend lokal/komputer sempat mati). Job otomatis dimasukkan ke antrean."
                        ),
                        workspace_id=job.workspace_id,
                        related_entity_type="upload_job",
                        related_entity_id=job.id,
                    )
                job.status = "Queued"
                pp = db.query(PostPlatform).filter(PostPlatform.id == job.post_platform_id).first()
                if pp:
                    pp.status = "Queued"
                promoted += 1
            if promoted:
                db.commit()
            return promoted
        finally:
            db.close()

    def check_expiring_tokens(self) -> int:
        """Notify user only when a token cannot auto-refresh (no refresh_token) or refresh_token itself is expiring."""
        db = SessionLocal()
        flagged = 0
        try:
            now = datetime.now(timezone.utc)
            soon = now + timedelta(hours=24)
            tokens = db.query(OAuthToken).filter(OAuthToken.expires_at.isnot(None)).all()
            for tok in tokens:
                # If the account has a refresh token (e.g. YouTube 1-hour access token), skip noisy 24h alerts
                # unless the refresh token itself is expiring within 24h.
                if tok.refresh_token_enc:
                    ref_exp = tok.refresh_expires_at
                    if ref_exp and ref_exp.tzinfo is None:
                        ref_exp = ref_exp.replace(tzinfo=timezone.utc)
                    if not ref_exp or ref_exp > soon:
                        continue

                exp = tok.expires_at
                if exp and exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
                if exp and exp <= soon:
                    acct = db.query(SocialAccount).filter(SocialAccount.id == tok.social_account_id).first()
                    if acct and acct.connection_status == "connected":
                        if exp <= now:
                            acct.connection_status = "expired"
                        create_notification(
                            db,
                            notification_type="token_expiring",
                            severity="warning",
                            title=f"Token {acct.platform.title()} segera kedaluwarsa",
                            message=f"Token akun '{acct.display_name}' kedaluwarsa pada {exp.isoformat()}. Silakan refresh atau reconnect.",
                            workspace_id=acct.workspace_id,
                            related_entity_type="social_account",
                            related_entity_id=acct.id,
                        )
                        flagged += 1
            if flagged:
                db.commit()
            return flagged
        finally:
            db.close()


scheduler_manager = SchedulerManager()
