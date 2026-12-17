"""Overview Dashboard, Notifications, Activity/Audit Logs, Settings, and Database Backup API."""
from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import (
    ApplicationSetting,
    AuditLog,
    MediaFile,
    Notification,
    Post,
    SocialAccount,
    UploadJob,
    User,
    Workspace,
)
from app.security.auth import get_current_user, log_audit
from app.security.crypto import encrypt_secret, mask_secret
from app.services.notifications import _try_send_email, _try_send_telegram
from app.utils.video import ffmpeg_available
from app.workers.upload_worker import upload_worker

router = APIRouter(prefix="/api/v1", tags=["system"])


@router.get("/overview")
def overview_dashboard(
    workspace_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    q_accounts = db.query(SocialAccount)
    q_media = db.query(MediaFile)
    q_jobs = db.query(UploadJob)
    q_posts = db.query(Post)
    if workspace_id:
        q_accounts = q_accounts.filter(SocialAccount.workspace_id == workspace_id)
        q_media = q_media.filter(MediaFile.workspace_id == workspace_id)
        q_jobs = q_jobs.filter(UploadJob.workspace_id == workspace_id)
        q_posts = q_posts.filter(Post.workspace_id == workspace_id)

    jobs = q_jobs.all()
    recent_jobs = q_jobs.order_by(UploadJob.created_at.desc()).limit(8).all()
    unread_notifs = db.query(Notification).filter(Notification.is_read == False).count()

    return {
        "counts": {
            "workspaces": db.query(Workspace).count(),
            "connected_accounts": q_accounts.filter(SocialAccount.connection_status == "connected").count(),
            "total_media": q_media.count(),
            "total_posts": q_posts.count(),
            "scheduled": sum(1 for j in jobs if j.status == "Scheduled"),
            "queued": sum(1 for j in jobs if j.status in ("Queued", "Validating", "Processing", "Uploading", "Awaiting Platform Processing")),
            "awaiting_approval": sum(1 for j in jobs if j.status == "Awaiting Approval"),
            "awaiting_manual": sum(1 for j in jobs if j.status == "Awaiting Manual Publishing"),
            "published": sum(1 for j in jobs if j.status == "Published"),
            "failed": sum(1 for j in jobs if j.status == "Failed"),
            "unread_notifications": unread_notifs,
        },
        "system": {
            "worker_paused": upload_worker.is_paused,
            "ffmpeg": ffmpeg_available(),
            "local_scheduler_notice": (
                "Scheduler berjalan di backend lokal. Jika komputer lokal dimatikan, jadwal publikasi otomatis "
                "tidak dapat dieksekusi hingga komputer/server kembali menyala (deploy ke VPS/Docker untuk operasi 24/7)."
            ),
        },
        "recent_jobs": [
            {
                "id": j.id,
                "status": j.status,
                "progress_pct": j.progress_pct,
                "scheduled_for": j.scheduled_for.isoformat() if j.scheduled_for else None,
                "error_message": j.error_message,
                "created_at": j.created_at.isoformat() if j.created_at else None,
            }
            for j in recent_jobs
        ],
    }


@router.get("/notifications")
def list_notifications(
    unread_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    q = db.query(Notification)
    if unread_only:
        q = q.filter(Notification.is_read == False)
    items = q.order_by(Notification.created_at.desc()).limit(100).all()
    unread_count = db.query(Notification).filter(Notification.is_read == False).count()
    return {
        "unread_count": unread_count,
        "notifications": [
            {
                "id": n.id,
                "workspace_id": n.workspace_id,
                "type": n.notification_type,
                "severity": n.severity,
                "title": n.title,
                "message": n.message,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in items
        ],
    }


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(notif_id: int, db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    n = db.query(Notification).filter(Notification.id == notif_id).first()
    if n:
        n.is_read = True
        db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def mark_all_notifications_read(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    db.query(Notification).filter(Notification.is_read == False).update({"is_read": True})
    db.commit()
    return {"ok": True}


@router.post("/notifications/test-telegram")
def test_telegram(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    ok, msg = _try_send_telegram(db, "SocialPilot Studio: Tes koneksi notifikasi Telegram berhasil.")
    return {"ok": ok, "message": msg}


@router.post("/notifications/test-email")
def test_email(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    ok, msg = _try_send_email(db, "SocialPilot Studio — Tes SMTP", "Tes koneksi notifikasi email SMTP berhasil.")
    return {"ok": ok, "message": msg}


@router.get("/audit-logs")
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return {
        "logs": [
            {
                "id": l.id,
                "user_id": l.user_id,
                "workspace_id": l.workspace_id,
                "action": l.action,
                "entity_type": l.entity_type,
                "entity_id": l.entity_id,
                "ip_address": l.ip_address,
                "details": l.details_json,
                "created_at": l.created_at.isoformat() if l.created_at else None,
            }
            for l in logs
        ]
    }


@router.get("/settings")
def get_app_settings(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    rows = db.query(ApplicationSetting).order_by(ApplicationSetting.key.asc()).all()
    return {
        "settings": [
            {
                "key": r.key,
                "value": mask_secret("configured") if (r.is_secret and r.value) else ("" if r.is_secret else r.value),
                "is_secret": r.is_secret,
                "has_value": bool(r.value),
                "description": r.description,
            }
            for r in rows
        ]
    }


class SettingsUpdatePayload(BaseModel):
    updates: dict[str, str]


@router.put("/settings")
def update_app_settings(
    payload: SettingsUpdatePayload,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    for k, v in payload.updates.items():
        row = db.query(ApplicationSetting).filter(ApplicationSetting.key == k).first()
        if not row:
            continue
        if row.is_secret:
            if v.strip():
                row.value = encrypt_secret(v.strip()) or ""
        else:
            row.value = v.strip()
    db.commit()
    log_audit(db, action="settings.update", user_id=user.id, details={"keys": list(payload.updates.keys())}, ip_address=request.client.host if request.client else "local")
    return {"message": "Pengaturan aplikasi berhasil disimpan."}


@router.post("/settings/backup")
def create_db_backup(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    settings = get_settings()
    if not settings.DATABASE_URL.startswith("sqlite:///"):
        raise HTTPException(status_code=400, detail="Backup file langsung tersedia untuk SQLite. Untuk PostgreSQL gunakan pg_dump.")
    db_file = Path(settings.DATABASE_URL.replace("sqlite:///", ""))
    if not db_file.is_absolute():
        db_file = (Path(__file__).resolve().parent.parent.parent / db_file).resolve()
    if not db_file.exists():
        raise HTTPException(status_code=404, detail="File database SQLite tidak ditemukan.")

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    backup_name = f"socialpilot_backup_{ts}.db"
    dest = settings.backups_dir / backup_name
    shutil.copy2(str(db_file), str(dest))
    log_audit(db, action="settings.db_backup", user_id=user.id, details={"backup_file": backup_name}, ip_address=request.client.host if request.client else "local")
    return {"backup_file": backup_name, "download_url": f"/api/v1/settings/backup/{backup_name}"}


@router.get("/settings/backup/{filename}")
def download_db_backup(filename: str, _user: User = Depends(get_current_user)):
    safe_name = Path(filename).name
    path = get_settings().backups_dir / safe_name
    if not path.exists():
        raise HTTPException(status_code=404, detail="File backup tidak ditemukan.")
    return FileResponse(path, media_type="application/octet-stream", filename=safe_name)
