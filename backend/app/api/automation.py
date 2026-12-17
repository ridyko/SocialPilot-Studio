"""Automation API: Folder Watcher rules & Recurring Schedules."""
from __future__ import annotations

from typing import Optional
from zoneinfo import available_timezones

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AutomationRule, Schedule, User, Workspace
from app.security.auth import get_current_user, log_audit
from app.workers.folder_watcher import folder_watcher

router = APIRouter(prefix="/api/v1/automation", tags=["automation"])


class AutomationRuleUpdate(BaseModel):
    watch_enabled: Optional[bool] = None
    auto_ai_metadata: Optional[bool] = None
    require_approval: Optional[bool] = None
    auto_schedule: Optional[bool] = None
    default_platforms: Optional[list[str]] = None


class ScheduleCreate(BaseModel):
    workspace_id: int
    platform: str = "all"
    name: str = Field(min_length=2, max_length=120)
    frequency: str = "daily"  # daily, weekly, monthly, custom
    cron_expression: str = "0 18 * * *"
    time_of_day: str = "18:00"
    days_of_week: list[str] = Field(default_factory=lambda: ["mon", "tue", "wed", "thu", "fri", "sat", "sun"])
    timezone: str = "Asia/Jakarta"


@router.get("/rules")
def list_rules(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    rules = db.query(AutomationRule).all()
    out = []
    for r in rules:
        ws = db.query(Workspace).filter(Workspace.id == r.workspace_id).first()
        out.append({
            "id": r.id,
            "workspace_id": r.workspace_id,
            "workspace_name": ws.name if ws else f"Workspace #{r.workspace_id}",
            "watch_enabled": r.watch_enabled,
            "watch_folder_path": r.watch_folder_path,
            "auto_ai_metadata": r.auto_ai_metadata,
            "require_approval": r.require_approval,
            "auto_schedule": r.auto_schedule,
            "default_platforms": r.default_platforms_json,
            "last_scan_at": r.last_scan_at.isoformat() if r.last_scan_at else None,
        })
    return {"rules": out}


@router.patch("/rules/{workspace_id}")
def update_rule(
    workspace_id: int,
    payload: AutomationRuleUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rule = db.query(AutomationRule).filter(AutomationRule.workspace_id == workspace_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Aturan otomatisasi workspace tidak ditemukan.")

    if payload.watch_enabled is not None:
        rule.watch_enabled = payload.watch_enabled
    if payload.auto_ai_metadata is not None:
        rule.auto_ai_metadata = payload.auto_ai_metadata
    if payload.require_approval is not None:
        rule.require_approval = payload.require_approval
    if payload.auto_schedule is not None:
        rule.auto_schedule = payload.auto_schedule
    if payload.default_platforms is not None:
        rule.default_platforms_json = payload.default_platforms

    db.commit()
    folder_watcher.sync_rules()
    log_audit(db, action="automation.rule_update", user_id=user.id, workspace_id=workspace_id, ip_address=request.client.host if request.client else "local")
    return {"message": "Pengaturan Folder Watcher diperbarui.", "watch_enabled": rule.watch_enabled}


@router.post("/rules/{workspace_id}/scan")
def scan_folder_now(workspace_id: int, db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    results = folder_watcher.scan_workspace_now(workspace_id)
    return {"scanned_count": len(results), "results": results}


@router.get("/schedules")
def list_schedules(
    workspace_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    q = db.query(Schedule)
    if workspace_id:
        q = q.filter(Schedule.workspace_id == workspace_id)
    items = q.order_by(Schedule.id.desc()).all()
    return {
        "schedules": [
            {
                "id": s.id,
                "workspace_id": s.workspace_id,
                "platform": s.platform,
                "name": s.name,
                "frequency": s.frequency,
                "cron_expression": s.cron_expression,
                "time_of_day": s.time_of_day,
                "days_of_week": s.days_of_week_json,
                "timezone": s.timezone,
                "is_paused": s.is_paused,
            }
            for s in items
        ]
    }


@router.post("/schedules", status_code=status.HTTP_201_CREATED)
def create_schedule(
    payload: ScheduleCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    if payload.timezone not in available_timezones():
        raise HTTPException(status_code=400, detail=f"Zona waktu tidak valid: {payload.timezone}")
    sched = Schedule(
        workspace_id=payload.workspace_id,
        platform=payload.platform,
        name=payload.name,
        frequency=payload.frequency,
        cron_expression=payload.cron_expression,
        time_of_day=payload.time_of_day,
        days_of_week_json=payload.days_of_week,
        timezone=payload.timezone,
    )
    db.add(sched)
    db.commit()
    db.refresh(sched)
    return {"id": sched.id, "message": "Aturan jadwal dibuat."}


@router.post("/schedules/{schedule_id}/toggle")
def toggle_schedule(schedule_id: int, db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    s = db.query(Schedule).filter(Schedule.id == schedule_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Jadwal tidak ditemukan.")
    s.is_paused = not s.is_paused
    db.commit()
    return {"id": s.id, "is_paused": s.is_paused}


@router.delete("/schedules/{schedule_id}")
def delete_schedule(schedule_id: int, db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    s = db.query(Schedule).filter(Schedule.id == schedule_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Jadwal tidak ditemukan.")
    db.delete(s)
    db.commit()
    return {"message": "Aturan jadwal dihapus."}
