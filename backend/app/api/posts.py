"""Universal Post Composer, Approval, Content Calendar, and Scheduling API."""
from __future__ import annotations

from pathlib import Path
import uuid
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo, available_timezones

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.integrations.youtube import client as yt_client
from app.models import MediaFile, Post, PostPlatform, PublishResult, SocialAccount, UploadJob, User, Workspace
from app.security.auth import get_current_user, log_audit
from app.workers.upload_worker import upload_worker

router = APIRouter(prefix="/api/v1/posts", tags=["posts"])


class PlatformTargetInput(BaseModel):
    platform: str  # youtube, instagram, tiktok, facebook
    social_account_id: Optional[int] = None
    content_format: str = "video"
    title: str = ""
    description: str = ""
    caption: str = ""
    hashtags: str = ""
    tags: list[str] = Field(default_factory=list)
    category_id: str = "22"
    privacy_status: str = "private"
    made_for_kids: bool = False
    playlist_id: str = ""
    allow_comments: bool = True
    allow_duet: bool = True
    allow_stitch: bool = True
    tiktok_publish_mode: str = "inbox"  # direct, inbox, manual
    commercial_content: dict = Field(default_factory=dict)
    custom_thumbnail_media_id: Optional[int] = None
    scheduled_at: Optional[str] = None  # ISO datetime string
    timezone: str = "Asia/Jakarta"


class CreatePostRequest(BaseModel):
    workspace_id: int
    media_file_id: Optional[int] = None
    title: str = ""
    description: str = ""
    transcript: str = ""
    action: str = "draft"  # draft, publish_now, schedule
    user_consent_confirmed: bool = False
    targets: list[PlatformTargetInput] = Field(min_length=1)


class RescheduleRequest(BaseModel):
    scheduled_at: str  # ISO string
    timezone: str = "Asia/Jakarta"


def _iso_utc(dt: Optional[datetime]) -> Optional[str]:
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _parse_scheduled_dt(iso_str: Optional[str], tz_name: str) -> Optional[datetime]:
    if not iso_str:
        return None
    if tz_name not in available_timezones():
        raise HTTPException(status_code=400, detail=f"Zona waktu tidak valid: {tz_name}")
    dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(tz_name))
    return dt.astimezone(timezone.utc)


def _serialize_post(db: Session, post: Post) -> dict:
    media = db.query(MediaFile).filter(MediaFile.id == post.media_file_id).first() if post.media_file_id else None
    platforms_out = []
    for pp in post.platforms:
        acct = db.query(SocialAccount).filter(SocialAccount.id == pp.social_account_id).first() if pp.social_account_id else None
        results = [
            {
                "id": r.id,
                "external_post_id": r.external_post_id,
                "external_url": r.external_url,
                "actual_privacy_status": r.actual_privacy_status,
                "publish_state": r.publish_state,
                "platform_notice": r.platform_notice,
                "published_at": r.published_at.isoformat() if r.published_at else None,
            }
            for r in pp.publish_results
        ]
        jobs = [
            {
                "id": j.id,
                "status": j.status,
                "progress_pct": j.progress_pct,
                "retry_count": j.retry_count,
                "error_message": j.error_message,
                "scheduled_for": j.scheduled_for.isoformat() if j.scheduled_for else None,
            }
            for j in pp.upload_jobs
        ]
        platforms_out.append({
            "id": pp.id,
            "platform": pp.platform,
            "social_account_id": pp.social_account_id,
            "account_name": acct.display_name if acct else None,
            "content_format": pp.content_format,
            "title": pp.title,
            "description": pp.description,
            "caption": pp.caption,
            "hashtags": pp.hashtags,
            "tags": pp.tags_json,
            "category_id": pp.category_id,
            "privacy_status": pp.privacy_status,
            "made_for_kids": pp.made_for_kids,
            "playlist_id": pp.playlist_id,
            "allow_comments": pp.allow_comments,
            "allow_duet": pp.allow_duet,
            "allow_stitch": pp.allow_stitch,
            "tiktok_publish_mode": pp.tiktok_publish_mode,
            "commercial_content": pp.commercial_content_json,
            "scheduled_at": _iso_utc(pp.scheduled_at),
            "timezone": pp.timezone,
            "status": pp.status,
            "user_consent_confirmed": pp.user_consent_confirmed,
            "publish_results": results,
            "upload_jobs": jobs,
        })

    return {
        "id": post.id,
        "workspace_id": post.workspace_id,
        "media_file_id": post.media_file_id,
        "media": {
            "id": media.id,
            "original_filename": media.original_filename,
            "aspect_ratio": media.aspect_ratio,
            "duration_sec": media.duration_sec,
            "thumbnail_url": f"/api/v1/media/{media.id}/thumbnail" if media.thumbnail_path else None,
            "stream_url": f"/api/v1/media/{media.id}/stream",
        } if media else None,
        "title": post.title,
        "description": post.description,
        "status": post.status,
        "requires_approval": post.requires_approval,
        "approved_at": post.approved_at.isoformat() if post.approved_at else None,
        "platforms": platforms_out,
        "created_at": post.created_at.isoformat() if post.created_at else None,
    }


@router.get("")
def list_posts(
    workspace_id: Optional[int] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    platform: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    q = db.query(Post)
    if workspace_id:
        q = q.filter(Post.workspace_id == workspace_id)
    if status_filter:
        q = q.filter(Post.status == status_filter)
    posts = q.order_by(Post.created_at.desc()).all()
    out = [_serialize_post(db, p) for p in posts]
    if platform:
        out = [p for p in out if any(t["platform"] == platform for t in p["platforms"])]
    return {"posts": out}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_post(
    payload: CreatePostRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ws = db.query(Workspace).filter(Workspace.id == payload.workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace tidak ditemukan.")

    media = None
    if payload.media_file_id:
        media = db.query(MediaFile).filter(MediaFile.id == payload.media_file_id).first()
        if not media:
            raise HTTPException(status_code=404, detail="Media tidak ditemukan.")

    # Duplicate schedule prevention: check if same media + same account already scheduled/queued
    for t in payload.targets:
        if media and t.social_account_id:
            dup_pp = (
                db.query(PostPlatform)
                .join(Post, Post.id == PostPlatform.post_id)
                .filter(
                    Post.media_file_id == media.id,
                    PostPlatform.social_account_id == t.social_account_id,
                    PostPlatform.status.in_(["Scheduled", "Queued", "Uploading", "Published"]),
                )
                .first()
            )
            if dup_pp:
                raise HTTPException(
                    status_code=409,
                    detail=f"Duplikasi dicegah: media ini sudah dijadwalkan/diunggah ke akun {t.platform} tersebut (status: {dup_pp.status}).",
                )

    if payload.action in ("publish_now", "schedule") and not payload.user_consent_confirmed:
        post_status = "Awaiting Approval"
    elif payload.action == "publish_now":
        post_status = "Queued"
    elif payload.action == "schedule":
        post_status = "Scheduled"
    else:
        post_status = "Draft"

    post = Post(
        workspace_id=ws.id,
        media_file_id=media.id if media else None,
        title=payload.title.strip() or (media.original_filename if media else "Untitled Post"),
        description=payload.description.strip(),
        transcript=payload.transcript.strip(),
        status=post_status,
        requires_approval=not payload.user_consent_confirmed,
        approved_by_id=user.id if payload.user_consent_confirmed else None,
        approved_at=datetime.now(timezone.utc) if payload.user_consent_confirmed else None,
    )
    db.add(post)
    db.flush()

    for t in payload.targets:
        sched_utc = _parse_scheduled_dt(t.scheduled_at, t.timezone or ws.timezone)
        if payload.action == "schedule" and not sched_utc:
            raise HTTPException(status_code=400, detail=f"Waktu jadwal wajib diisi untuk target {t.platform}.")

        custom_thumb_path = None
        if t.custom_thumbnail_media_id:
            thumb_media = db.query(MediaFile).filter(MediaFile.id == t.custom_thumbnail_media_id).first()
            if thumb_media:
                custom_thumb_path = thumb_media.file_path

        idem = f"pp-{ws.id}-{post.id}-{t.platform}-{uuid.uuid4().hex[:10]}"
        pp = PostPlatform(
            post_id=post.id,
            social_account_id=t.social_account_id,
            platform=t.platform.lower(),
            content_format=t.content_format,
            title=t.title.strip() or post.title,
            description=t.description.strip() or post.description,
            caption=t.caption.strip() or t.description.strip() or post.description,
            hashtags=t.hashtags.strip(),
            tags_json=t.tags,
            category_id=t.category_id,
            privacy_status=t.privacy_status,
            made_for_kids=t.made_for_kids,
            playlist_id=t.playlist_id,
            allow_comments=t.allow_comments,
            allow_duet=t.allow_duet,
            allow_stitch=t.allow_stitch,
            tiktok_publish_mode=t.tiktok_publish_mode,
            commercial_content_json=t.commercial_content,
            custom_thumbnail_path=custom_thumb_path,
            scheduled_at=sched_utc,
            timezone=t.timezone or ws.timezone,
            status=post_status,
            idempotency_key=idem,
            user_consent_confirmed=payload.user_consent_confirmed,
        )
        db.add(pp)
        db.flush()

        if post_status != "Draft":
            db.add(
                UploadJob(
                    workspace_id=ws.id,
                    post_platform_id=pp.id,
                    status=post_status,
                    scheduled_for=sched_utc,
                    idempotency_key=f"job-{idem}",
                )
            )

    db.commit()
    db.refresh(post)
    ip = request.client.host if request.client else "local"
    log_audit(db, action="post.create", user_id=user.id, workspace_id=ws.id, entity_type="post", entity_id=post.id, ip_address=ip)
    return {"post": _serialize_post(db, post)}


@router.post("/{post_id}/approve")
def approve_post(
    post_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post tidak ditemukan.")

    now = datetime.now(timezone.utc)
    post.requires_approval = False
    post.approved_by_id = user.id
    post.approved_at = now

    for pp in post.platforms:
        pp.user_consent_confirmed = True
        pp_sched = pp.scheduled_at.replace(tzinfo=timezone.utc) if (pp.scheduled_at and pp.scheduled_at.tzinfo is None) else pp.scheduled_at
        target_status = "Scheduled" if (pp_sched and pp_sched > now) else "Queued"
        pp.status = target_status
        existing_job = db.query(UploadJob).filter(UploadJob.post_platform_id == pp.id).first()
        if existing_job:
            existing_job.status = target_status
        else:
            db.add(
                UploadJob(
                    workspace_id=post.workspace_id,
                    post_platform_id=pp.id,
                    status=target_status,
                    scheduled_for=pp.scheduled_at,
                    idempotency_key=f"job-{pp.idempotency_key}",
                )
            )

    post.status = "Queued"
    db.commit()
    ip = request.client.host if request.client else "local"
    log_audit(db, action="post.approve", user_id=user.id, workspace_id=post.workspace_id, entity_type="post", entity_id=post.id, ip_address=ip)
    return {"post": _serialize_post(db, post)}


@router.patch("/targets/{post_platform_id}/reschedule")
def reschedule_target(
    post_platform_id: int,
    payload: RescheduleRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    pp = db.query(PostPlatform).filter(PostPlatform.id == post_platform_id).first()
    if not pp:
        raise HTTPException(status_code=404, detail="Target post tidak ditemukan.")
    sched_utc = _parse_scheduled_dt(payload.scheduled_at, payload.timezone)
    if not sched_utc:
        raise HTTPException(status_code=400, detail="Waktu jadwal baru tidak valid.")

    # Conflict check (within 15 min on same account)
    conflict = False
    if pp.social_account_id:
        others = (
            db.query(PostPlatform)
            .filter(
                PostPlatform.id != pp.id,
                PostPlatform.social_account_id == pp.social_account_id,
                PostPlatform.scheduled_at.isnot(None),
                PostPlatform.status.in_(["Scheduled", "Queued"]),
            )
            .all()
        )
        for o in others:
            o_dt = o.scheduled_at.replace(tzinfo=timezone.utc) if o.scheduled_at and o.scheduled_at.tzinfo is None else o.scheduled_at
            if o_dt and abs((o_dt - sched_utc).total_seconds()) < 900:
                conflict = True
                break

    pp.scheduled_at = sched_utc
    pp.timezone = payload.timezone
    pp.status = "Scheduled"
    for job in pp.upload_jobs:
        if job.status in ("Scheduled", "Queued", "Failed", "Cancelled"):
            job.scheduled_for = sched_utc
            job.status = "Scheduled"
    db.commit()

    ip = request.client.host if request.client else "local"
    log_audit(db, action="post.reschedule", user_id=user.id, entity_type="post_platform", entity_id=pp.id, ip_address=ip)
    return {"message": "Jadwal berhasil diperbarui.", "scheduled_at": sched_utc.isoformat(), "schedule_conflict": conflict}


@router.get("/calendar")
def calendar_events(
    workspace_id: Optional[int] = Query(default=None),
    platform: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    q = db.query(PostPlatform).join(Post, Post.id == PostPlatform.post_id)
    if workspace_id:
        q = q.filter(Post.workspace_id == workspace_id)
    if platform:
        q = q.filter(PostPlatform.platform == platform)
    items = q.order_by(PostPlatform.scheduled_at.asc()).all()

    events = []
    for pp in items:
        dt = pp.scheduled_at or pp.created_at
        events.append({
            "id": pp.id,
            "post_id": pp.post_id,
            "workspace_id": pp.post.workspace_id,
            "platform": pp.platform,
            "title": pp.title or pp.post.title,
            "status": pp.status,
            "scheduled_at": _iso_utc(dt),
            "timezone": pp.timezone,
            "social_account_id": pp.social_account_id,
        })
    return {"events": events}


@router.post("/targets/{post_platform_id}/thumbnail")
async def upload_published_thumbnail(
    post_platform_id: int,
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Upload or update custom thumbnail for an already-published YouTube video."""
    pp = db.query(PostPlatform).filter(PostPlatform.id == post_platform_id).first()
    if not pp:
        raise HTTPException(status_code=404, detail="Target post tidak ditemukan.")
    if pp.platform != "youtube":
        raise HTTPException(status_code=400, detail="Update thumbnail pasca-upload saat ini hanya didukung untuk YouTube.")

    pub = (
        db.query(PublishResult)
        .filter(PublishResult.post_platform_id == pp.id, PublishResult.external_post_id != "")
        .first()
    )
    if not pub:
        raise HTTPException(status_code=400, detail="Video belum memiliki Video ID YouTube (belum terunggah).")

    acct = db.query(SocialAccount).filter(SocialAccount.id == pp.social_account_id).first() if pp.social_account_id else None
    if not acct:
        raise HTTPException(status_code=400, detail="Akun YouTube terkait tidak ditemukan.")

    ext = Path(file.filename or "thumb.jpg").suffix.lower()
    if ext not in {".jpg", ".jpeg", ".png"}:
        raise HTTPException(status_code=400, detail="Format thumbnail harus JPG atau PNG.")

    raw_bytes = await file.read()
    await file.close()
    if len(raw_bytes) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Ukuran thumbnail YouTube maksimal 2 MB.")

    settings = get_settings()
    thumb_path = settings.thumbnails_dir / f"custom_{pp.id}_{uuid.uuid4().hex[:8]}{ext}"
    thumb_path.write_bytes(raw_bytes)

    try:
        token = upload_worker._ensure_fresh_access_token(db, acct)
        ok, msg = yt_client.upload_thumbnail_detail(token, pub.external_post_id, thumb_path)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    if not ok:
        raise HTTPException(status_code=502, detail=msg)

    pp.custom_thumbnail_path = str(thumb_path)
    db.commit()
    log_audit(
        db,
        action="post.thumbnail_updated",
        user_id=user.id,
        workspace_id=pp.post.workspace_id,
        entity_type="post_platform",
        entity_id=pp.id,
        ip_address=request.client.host if request.client else "local",
    )
    return {"message": msg, "video_id": pub.external_post_id}
