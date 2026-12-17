"""Multi-workspace management API (unlimited workspaces, BIRUNATIKA & Bloxdayo Studio defaults)."""
from __future__ import annotations

import re
from typing import Optional
from zoneinfo import available_timezones

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AutomationRule, MediaFile, Post, SocialAccount, User, Workspace
from app.security.auth import get_current_user, log_audit
from app.services.bootstrap import ensure_workspace_folders

router = APIRouter(prefix="/api/v1/workspaces", tags=["workspaces"])


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    niche: str = Field(default="", max_length=300)
    target_audience: str = Field(default="Global", max_length=120)
    language: str = Field(default="English", max_length=64)
    timezone: str = Field(default="Asia/Jakarta", max_length=64)
    default_hashtags: str = Field(default="")
    default_schedule_json: dict = Field(default_factory=dict)


class WorkspaceUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    niche: Optional[str] = Field(default=None, max_length=300)
    target_audience: Optional[str] = Field(default=None, max_length=120)
    language: Optional[str] = Field(default=None, max_length=64)
    timezone: Optional[str] = Field(default=None, max_length=64)
    default_hashtags: Optional[str] = None
    default_schedule_json: Optional[dict] = None
    is_active: Optional[bool] = None


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", name.strip().lower()).strip("-")
    return s or "workspace"


def _serialize_workspace(db: Session, ws: Workspace) -> dict:
    accounts_count = db.query(SocialAccount).filter(SocialAccount.workspace_id == ws.id).count()
    media_count = db.query(MediaFile).filter(MediaFile.workspace_id == ws.id).count()
    posts_count = db.query(Post).filter(Post.workspace_id == ws.id).count()
    return {
        "id": ws.id,
        "name": ws.name,
        "slug": ws.slug,
        "niche": ws.niche,
        "target_audience": ws.target_audience,
        "language": ws.language,
        "timezone": ws.timezone,
        "default_hashtags": ws.default_hashtags,
        "default_schedule_json": ws.default_schedule_json,
        "folder_name": ws.folder_name,
        "is_active": ws.is_active,
        "stats": {
            "accounts": accounts_count,
            "media_files": media_count,
            "posts": posts_count,
        },
        "created_at": ws.created_at.isoformat() if ws.created_at else None,
        "updated_at": ws.updated_at.isoformat() if ws.updated_at else None,
    }


@router.get("")
def list_workspaces(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    items = db.query(Workspace).order_by(Workspace.id.asc()).all()
    return {"workspaces": [_serialize_workspace(db, w) for w in items]}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if payload.timezone not in available_timezones():
        raise HTTPException(status_code=400, detail=f"Zona waktu IANA tidak valid: {payload.timezone}")

    base_slug = _slugify(payload.name)
    slug = base_slug
    idx = 2
    while db.query(Workspace).filter(Workspace.slug == slug).first():
        slug = f"{base_slug}-{idx}"
        idx += 1

    if db.query(Workspace).filter(Workspace.name == payload.name.strip()).first():
        raise HTTPException(status_code=400, detail="Nama workspace sudah digunakan.")

    folder_name = re.sub(r"[^A-Z0-9_]+", "_", payload.name.strip().upper()).strip("_") or f"WS_{slug.upper()}"
    ws = Workspace(
        name=payload.name.strip(),
        slug=slug,
        niche=payload.niche.strip(),
        target_audience=payload.target_audience.strip(),
        language=payload.language.strip(),
        timezone=payload.timezone.strip(),
        default_hashtags=payload.default_hashtags.strip(),
        default_schedule_json=payload.default_schedule_json,
        folder_name=folder_name,
    )
    db.add(ws)
    db.flush()

    folder_path = ensure_workspace_folders(folder_name)
    db.add(
        AutomationRule(
            workspace_id=ws.id,
            watch_enabled=False,
            watch_folder_path=str(folder_path),
            auto_ai_metadata=True,
            require_approval=True,
            auto_schedule=False,
            default_platforms_json=["youtube"],
        )
    )
    db.commit()
    db.refresh(ws)

    ip = request.client.host if request.client else "local"
    log_audit(db, action="workspace.create", user_id=user.id, workspace_id=ws.id, entity_type="workspace", entity_id=ws.id, ip_address=ip)
    return {"workspace": _serialize_workspace(db, ws)}


@router.patch("/{workspace_id}")
def update_workspace(
    workspace_id: int,
    payload: WorkspaceUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace tidak ditemukan.")

    if payload.timezone is not None and payload.timezone not in available_timezones():
        raise HTTPException(status_code=400, detail=f"Zona waktu IANA tidak valid: {payload.timezone}")

    for field in ("name", "niche", "target_audience", "language", "timezone", "default_hashtags", "default_schedule_json", "is_active"):
        val = getattr(payload, field)
        if val is not None:
            setattr(ws, field, val.strip() if isinstance(val, str) else val)

    db.commit()
    db.refresh(ws)
    ip = request.client.host if request.client else "local"
    log_audit(db, action="workspace.update", user_id=user.id, workspace_id=ws.id, entity_type="workspace", entity_id=ws.id, ip_address=ip)
    return {"workspace": _serialize_workspace(db, ws)}


@router.delete("/{workspace_id}")
def delete_workspace(
    workspace_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace tidak ditemukan.")
    if db.query(Workspace).count() <= 1:
        raise HTTPException(status_code=400, detail="Minimal harus ada satu workspace aktif.")
    name = ws.name
    db.delete(ws)
    db.commit()
    ip = request.client.host if request.client else "local"
    log_audit(db, action="workspace.delete", user_id=user.id, entity_type="workspace", entity_id=workspace_id, ip_address=ip, details={"name": name})
    return {"message": f"Workspace '{name}' dihapus."}
