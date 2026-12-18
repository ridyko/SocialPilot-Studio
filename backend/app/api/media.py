"""Media Library API: upload, SHA-256 duplicate detection, FFprobe metadata, thumbnails, streaming, optional conversion."""
from __future__ import annotations

import asyncio
import re
import shutil
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import MediaFile, Post, PostPlatform, PublishResult, User, Workspace
from app.security.auth import get_current_user, log_audit
from app.utils.video import compute_sha256, convert_video_copy, generate_thumbnail, probe_media, validate_media

router = APIRouter(prefix="/api/v1/media", tags=["media"])

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".jpg", ".jpeg", ".png", ".webp"}


def _safe_storage_filename(name: str) -> str:
    """Sanitize filename for cross-platform safety (Windows forbids <>:\"/\\|?*)."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return cleaned or "media.mp4"


def _serialize_media(db: Session, m: MediaFile) -> dict:
    # Find published/scheduled platforms for badges & usage_status (including custom thumbnails)
    published_platforms = []
    posts = db.query(Post).filter(Post.media_file_id == m.id).all()
    post_ids = [p.id for p in posts]
    active_statuses: set[str] = set()
    seen_pp_ids: set[int] = set()

    used_platforms: set[str] = set()
    active_non_failed = {"Scheduled", "Queued", "Validating", "Processing", "Uploading", "Awaiting Platform Processing", "Published", "Awaiting Manual Publishing"}

    if post_ids:
        pps = db.query(PostPlatform).filter(PostPlatform.post_id.in_(post_ids)).all()
        for pp in pps:
            seen_pp_ids.add(pp.id)
            published_platforms.append({"platform": pp.platform, "status": pp.status})
            active_statuses.add(pp.status)
            if pp.status in active_non_failed:
                used_platforms.add(pp.platform)

    # Also check if this media file was used as a custom_thumbnail_path
    if m.file_path:
        thumb_pps = db.query(PostPlatform).filter(PostPlatform.custom_thumbnail_path == m.file_path).all()
        for pp in thumb_pps:
            if pp.id not in seen_pp_ids:
                published_platforms.append({"platform": pp.platform, "status": pp.status})
                active_statuses.add(pp.status)
                if pp.status in active_non_failed:
                    used_platforms.add(pp.platform)

    if active_statuses & {"Published", "Awaiting Manual Publishing"}:
        usage_status = "published"
    elif active_statuses & {"Scheduled", "Queued", "Validating", "Processing", "Uploading", "Awaiting Platform Processing"}:
        usage_status = "scheduled"
    else:
        usage_status = "ready"

    return {
        "id": m.id,
        "workspace_id": m.workspace_id,
        "original_filename": m.original_filename,
        "stored_filename": m.stored_filename,
        "sha256_hash": m.sha256_hash,
        "mime_type": m.mime_type,
        "media_kind": m.media_kind,
        "file_size_bytes": m.file_size_bytes,
        "duration_sec": m.duration_sec,
        "width": m.width,
        "height": m.height,
        "aspect_ratio": m.aspect_ratio,
        "video_codec": m.video_codec,
        "audio_codec": m.audio_codec,
        "fps": m.fps,
        "validation_status": m.validation_status,
        "validation_notes": m.validation_notes_json,
        "source_type": m.source_type,
        "has_thumbnail": bool(m.thumbnail_path and Path(m.thumbnail_path).exists()),
        "thumbnail_url": f"/api/v1/media/{m.id}/thumbnail" if m.thumbnail_path else None,
        "stream_url": f"/api/v1/media/{m.id}/stream",
        "platform_badges": published_platforms,
        "used_platforms": sorted(used_platforms),
        "usage_status": usage_status,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


@router.get("")
def list_media(
    workspace_id: Optional[int] = Query(default=None),
    search: str = Query(default=""),
    aspect_ratio: Optional[str] = Query(default=None),
    validation_status: Optional[str] = Query(default=None),
    sort: str = Query(default="newest"),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    q = db.query(MediaFile)
    if workspace_id:
        q = q.filter(MediaFile.workspace_id == workspace_id)
    if search.strip():
        q = q.filter(MediaFile.original_filename.ilike(f"%{search.strip()}%"))
    if aspect_ratio:
        q = q.filter(MediaFile.aspect_ratio == aspect_ratio)
    if validation_status:
        q = q.filter(MediaFile.validation_status == validation_status)

    if sort == "oldest":
        q = q.order_by(MediaFile.created_at.asc())
    elif sort == "largest":
        q = q.order_by(MediaFile.file_size_bytes.desc())
    elif sort == "name":
        q = q.order_by(MediaFile.original_filename.asc())
    else:
        q = q.order_by(MediaFile.created_at.desc())

    items = q.all()
    total_bytes = sum(i.file_size_bytes for i in items)
    return {
        "media": [_serialize_media(db, m) for m in items],
        "storage": {
            "total_files": len(items),
            "total_bytes": total_bytes,
            "total_mb": round(total_bytes / (1024 * 1024), 2),
        },
    }


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_media(
    request: Request,
    workspace_id: int = Form(...),
    allow_duplicate: bool = Form(default=False),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace tidak ditemukan.")

    orig_name = Path(file.filename or "upload.mp4").name
    ext = Path(orig_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Format file '{ext}' tidak didukung. Gunakan MP4, MOV, MKV, WebM, JPG, atau PNG.")

    settings = get_settings()
    safe_name = _safe_storage_filename(orig_name)
    stored_name = f"{uuid.uuid4().hex}_{safe_name}"
    dest_path = settings.media_dir / stored_name

    # Stream file safely to disk
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    written = 0
    try:
        with dest_path.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    out.close()
                    dest_path.unlink(missing_ok=True)
                    raise HTTPException(status_code=413, detail=f"Ukuran file melebihi batas {settings.MAX_UPLOAD_SIZE_MB} MB.")
                out.write(chunk)
    finally:
        await file.close()

    sha = await asyncio.to_thread(compute_sha256, dest_path)
    existing = db.query(MediaFile).filter(MediaFile.workspace_id == ws.id, MediaFile.sha256_hash == sha).first()
    if existing and not allow_duplicate:
        dest_path.unlink(missing_ok=True)
        return {
            "duplicate": True,
            "message": f"File identik sudah ada di Media Library ('{existing.original_filename}').",
            "media": _serialize_media(db, existing),
        }

    meta = await asyncio.to_thread(probe_media, dest_path)
    val_status, val_notes = validate_media(meta, orig_name)
    is_image = meta.get("is_image", False)

    thumb_path_str: Optional[str] = None
    if not is_image:
        thumb_path = settings.thumbnails_dir / f"{uuid.uuid4().hex}.jpg"
        if await asyncio.to_thread(generate_thumbnail, dest_path, thumb_path, 1.0):
            thumb_path_str = str(thumb_path)
    else:
        thumb_path_str = str(dest_path)

    media = MediaFile(
        workspace_id=ws.id,
        original_filename=orig_name,
        stored_filename=stored_name,
        file_path=str(dest_path),
        thumbnail_path=thumb_path_str,
        sha256_hash=sha,
        mime_type=file.content_type or ("image/jpeg" if is_image else "video/mp4"),
        media_kind="image" if is_image else "video",
        file_size_bytes=meta.get("file_size_bytes", written),
        duration_sec=meta.get("duration_sec"),
        width=meta.get("width"),
        height=meta.get("height"),
        aspect_ratio=meta.get("aspect_ratio", "unknown"),
        video_codec=meta.get("video_codec", ""),
        audio_codec=meta.get("audio_codec", ""),
        fps=meta.get("fps"),
        validation_status=val_status,
        validation_notes_json=val_notes,
        source_type="manual",
    )
    db.add(media)
    db.commit()
    db.refresh(media)

    ip = request.client.host if request.client else "local"
    log_audit(db, action="media.upload", user_id=user.id, workspace_id=ws.id, entity_type="media_file", entity_id=media.id, ip_address=ip)
    return {"duplicate": False, "media": _serialize_media(db, media)}


@router.get("/{media_id}/stream")
def stream_media(media_id: int, db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    media = db.query(MediaFile).filter(MediaFile.id == media_id).first()
    if not media or not Path(media.file_path).exists():
        raise HTTPException(status_code=404, detail="File media tidak ditemukan.")
    return FileResponse(media.file_path, media_type=media.mime_type, filename=media.original_filename)


@router.get("/{media_id}/thumbnail")
def get_thumbnail(media_id: int, db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    media = db.query(MediaFile).filter(MediaFile.id == media_id).first()
    if not media or not media.thumbnail_path or not Path(media.thumbnail_path).exists():
        raise HTTPException(status_code=404, detail="Thumbnail tidak tersedia.")
    return FileResponse(media.thumbnail_path, media_type="image/jpeg")


class ConvertRequest(BaseModel):
    user_approved: bool = False
    crf: int = 23
    max_height: Optional[int] = 1080


@router.post("/{media_id}/convert")
def convert_media(
    media_id: int,
    payload: ConvertRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not payload.user_approved:
        raise HTTPException(status_code=400, detail="Persetujuan pengguna wajib sebelum mengonversi/mengompresi video.")
    media = db.query(MediaFile).filter(MediaFile.id == media_id).first()
    if not media or media.media_kind != "video":
        raise HTTPException(status_code=404, detail="Video tidak ditemukan.")

    settings = get_settings()
    new_orig = f"{Path(media.original_filename).stem}_converted.mp4"
    stored_name = f"{uuid.uuid4().hex}_{_safe_storage_filename(new_orig)}"
    out_path = settings.media_dir / stored_name

    ok, msg = convert_video_copy(Path(media.file_path), out_path, crf=payload.crf, max_height=payload.max_height)
    if not ok:
        raise HTTPException(status_code=500, detail=msg)

    sha = compute_sha256(out_path)
    meta = probe_media(out_path)
    val_status, val_notes = validate_media(meta, new_orig)
    thumb_path = settings.thumbnails_dir / f"{uuid.uuid4().hex}.jpg"
    has_thumb = generate_thumbnail(out_path, thumb_path, timestamp_sec=1.0)

    new_media = MediaFile(
        workspace_id=media.workspace_id,
        original_filename=new_orig,
        stored_filename=stored_name,
        file_path=str(out_path),
        thumbnail_path=str(thumb_path) if has_thumb else None,
        sha256_hash=sha,
        mime_type="video/mp4",
        media_kind="video",
        file_size_bytes=meta.get("file_size_bytes", 0),
        duration_sec=meta.get("duration_sec"),
        width=meta.get("width"),
        height=meta.get("height"),
        aspect_ratio=meta.get("aspect_ratio", "unknown"),
        video_codec=meta.get("video_codec", ""),
        audio_codec=meta.get("audio_codec", ""),
        fps=meta.get("fps"),
        validation_status=val_status,
        validation_notes_json=val_notes,
        source_type="manual",
    )
    db.add(new_media)
    db.commit()
    db.refresh(new_media)

    ip = request.client.host if request.client else "local"
    log_audit(db, action="media.convert", user_id=user.id, workspace_id=media.workspace_id, entity_type="media_file", entity_id=new_media.id, ip_address=ip)
    return {"message": msg, "media": _serialize_media(db, new_media)}


class BulkDeleteRequest(BaseModel):
    ids: list[int]


@router.post("/bulk-delete")
def bulk_delete_media(
    payload: BulkDeleteRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    deleted = 0
    for mid in payload.ids:
        m = db.query(MediaFile).filter(MediaFile.id == mid).first()
        if m:
            # Remove managed copy only; never delete original folder_watcher source!
            if m.file_path and Path(m.file_path).exists():
                Path(m.file_path).unlink(missing_ok=True)
            if m.thumbnail_path and m.thumbnail_path != m.file_path and Path(m.thumbnail_path).exists():
                Path(m.thumbnail_path).unlink(missing_ok=True)
            db.delete(m)
            deleted += 1
    db.commit()
    ip = request.client.host if request.client else "local"
    log_audit(db, action="media.bulk_delete", user_id=user.id, details={"deleted_count": deleted}, ip_address=ip)
    return {"deleted": deleted}
