"""Upload Queue management API: inspect, retry (with duplicate check), cancel, pause/resume."""
from __future__ import annotations

from datetime import timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Post, PostPlatform, PublishResult, SocialAccount, UploadJob, User
from app.security.auth import get_current_user, log_audit
from app.workers.upload_worker import upload_worker

router = APIRouter(prefix="/api/v1/queue", tags=["queue"])


def _iso_utc(dt) -> Optional[str]:
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _serialize_job(db: Session, job: UploadJob) -> dict:
    pp = db.query(PostPlatform).filter(PostPlatform.id == job.post_platform_id).first()
    post = db.query(Post).filter(Post.id == pp.post_id).first() if pp else None
    acct = db.query(SocialAccount).filter(SocialAccount.id == pp.social_account_id).first() if pp and pp.social_account_id else None
    results = db.query(PublishResult).filter(PublishResult.post_platform_id == pp.id).all() if pp else []

    return {
        "id": job.id,
        "workspace_id": job.workspace_id,
        "post_id": post.id if post else None,
        "post_platform_id": job.post_platform_id,
        "title": (pp.title if pp and pp.title else (post.title if post else f"Job #{job.id}")),
        "platform": pp.platform if pp else "unknown",
        "account_name": acct.display_name if acct else "Belum dipilih",
        "status": job.status,
        "progress_pct": job.progress_pct,
        "retry_count": job.retry_count,
        "max_retries": job.max_retries,
        "scheduled_for": _iso_utc(job.scheduled_for),
        "next_retry_at": _iso_utc(job.next_retry_at),
        "started_at": _iso_utc(job.started_at),
        "completed_at": _iso_utc(job.completed_at),
        "error_code": job.error_code,
        "error_message": job.error_message,
        "attempts": [
            {
                "id": a.id,
                "attempt_number": a.attempt_number,
                "status": a.status,
                "started_at": _iso_utc(a.started_at),
                "finished_at": _iso_utc(a.finished_at),
                "response_summary": a.response_summary,
                "error_detail": a.error_detail,
            }
            for a in job.attempts
        ],
        "publish_results": [
            {
                "external_post_id": r.external_post_id,
                "external_url": r.external_url,
                "actual_privacy_status": r.actual_privacy_status,
                "publish_state": r.publish_state,
                "platform_notice": r.platform_notice,
                "published_at": _iso_utc(r.published_at),
            }
            for r in results
        ],
        "created_at": _iso_utc(job.created_at),
    }


@router.get("")
def list_queue(
    workspace_id: Optional[int] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    q = db.query(UploadJob)
    if workspace_id:
        q = q.filter(UploadJob.workspace_id == workspace_id)
    if status_filter:
        statuses = [s.strip() for s in status_filter.split(",") if s.strip()]
        q = q.filter(UploadJob.status.in_(statuses))
    jobs = q.order_by(UploadJob.created_at.desc()).all()
    return {
        "worker_paused": upload_worker.is_paused,
        "jobs": [_serialize_job(db, j) for j in jobs],
    }


@router.post("/pause")
def pause_queue(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    upload_worker.pause()
    log_audit(db, action="queue.pause", user_id=user.id, ip_address=request.client.host if request.client else "local")
    return {"worker_paused": True, "message": "Antrean upload dijeda."}


@router.post("/resume")
def resume_queue(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    upload_worker.resume()
    log_audit(db, action="queue.resume", user_id=user.id, ip_address=request.client.host if request.client else "local")
    return {"worker_paused": False, "message": "Antrean upload dilanjutkan."}


@router.post("/{job_id}/retry")
def retry_job(job_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = db.query(UploadJob).filter(UploadJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    if job.status == "Published":
        raise HTTPException(status_code=400, detail="Job sudah berstatus Published; retry dibatalkan untuk mencegah duplikasi.")
    job.status = "Queued"
    job.next_retry_at = None
    job.error_message = None
    pp = db.query(PostPlatform).filter(PostPlatform.id == job.post_platform_id).first()
    if pp:
        pp.status = "Queued"
    db.commit()
    log_audit(db, action="queue.retry", user_id=user.id, workspace_id=job.workspace_id, entity_type="upload_job", entity_id=job.id, ip_address=request.client.host if request.client else "local")
    return {"message": "Job dimasukkan kembali ke antrean.", "job": _serialize_job(db, job)}


@router.post("/{job_id}/cancel")
def cancel_job(job_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    job = db.query(UploadJob).filter(UploadJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    if job.status in ("Published", "Uploading"):
        raise HTTPException(status_code=400, detail=f"Job berstatus '{job.status}' tidak dapat dibatalkan.")
    job.status = "Cancelled"
    pp = db.query(PostPlatform).filter(PostPlatform.id == job.post_platform_id).first()
    if pp:
        pp.status = "Cancelled"
    db.commit()
    log_audit(db, action="queue.cancel", user_id=user.id, workspace_id=job.workspace_id, entity_type="upload_job", entity_id=job.id, ip_address=request.client.host if request.client else "local")
    return {"message": "Job berhasil dibatalkan.", "job": _serialize_job(db, job)}


@router.delete("/{job_id}")
def delete_job(job_id: int, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Remove a non-published job from the queue and release its media back to Ready if unused."""
    job = db.query(UploadJob).filter(UploadJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    if job.status in ("Published", "Uploading"):
        raise HTTPException(status_code=400, detail=f"Job berstatus '{job.status}' tidak dapat dihapus.")

    ws_id = job.workspace_id
    pp = db.query(PostPlatform).filter(PostPlatform.id == job.post_platform_id).first()
    db.delete(job)
    db.flush()

    if pp:
        has_pub = db.query(PublishResult).filter(PublishResult.post_platform_id == pp.id).first()
        other_jobs = db.query(UploadJob).filter(UploadJob.post_platform_id == pp.id).count()
        if not has_pub and other_jobs == 0:
            post_id = pp.post_id
            db.delete(pp)
            db.flush()
            remaining_pps = db.query(PostPlatform).filter(PostPlatform.post_id == post_id).count()
            if remaining_pps == 0:
                post = db.query(Post).filter(Post.id == post_id).first()
                if post:
                    db.delete(post)

    db.commit()
    log_audit(db, action="queue.delete", user_id=user.id, workspace_id=ws_id, entity_type="upload_job", entity_id=job_id, ip_address=request.client.host if request.client else "local")
    return {"message": "Job dibatalkan dan dihapus dari antrean."}
