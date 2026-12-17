"""Real Analytics API: fetches authentic metrics from official APIs or honestly reports N/A with reason."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.integrations.facebook import client as fb_client
from app.integrations.instagram import client as ig_client
from app.integrations.youtube import client as yt_client
from app.models import AnalyticsSnapshot, ApiConfiguration, PublishResult, SocialAccount, UploadJob, User
from app.security.auth import get_current_user
from app.security.crypto import decrypt_secret, encrypt_secret
from app.workers.upload_worker import upload_worker

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])


@router.get("/summary")
def analytics_summary(
    workspace_id: Optional[int] = Query(default=None),
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    job_q = db.query(UploadJob).filter(UploadJob.created_at >= cutoff)
    if workspace_id:
        job_q = job_q.filter(UploadJob.workspace_id == workspace_id)
    jobs = job_q.all()

    total_jobs = len(jobs)
    published_jobs = sum(1 for j in jobs if j.status == "Published")
    failed_jobs = sum(1 for j in jobs if j.status == "Failed")
    success_rate = round((published_jobs / total_jobs) * 100.0, 2) if total_jobs > 0 else None
    failure_rate = round((failed_jobs / total_jobs) * 100.0, 2) if total_jobs > 0 else None

    snap_q = db.query(AnalyticsSnapshot).filter(AnalyticsSnapshot.snapshot_date >= cutoff)
    if workspace_id:
        snap_q = snap_q.filter(AnalyticsSnapshot.workspace_id == workspace_id)
    snaps = snap_q.order_by(AnalyticsSnapshot.snapshot_date.asc(), AnalyticsSnapshot.id.asc()).all()

    # Keep only the latest snapshot per (social_account_id, platform) so repeated syncs never double-count!
    latest_by_account: dict[tuple[Optional[int], str], AnalyticsSnapshot] = {}
    for s in snaps:
        latest_by_account[(s.social_account_id, s.platform)] = s
    latest_snaps = list(latest_by_account.values())

    available_snaps = [s for s in latest_snaps if s.data_available]
    has_real_metrics = len(available_snaps) > 0

    totals = {
        "views": sum(s.views or 0 for s in available_snaps) if has_real_metrics else None,
        "likes": sum(s.likes or 0 for s in available_snaps) if has_real_metrics else None,
        "comments": sum(s.comments or 0 for s in available_snaps) if has_real_metrics else None,
        "shares": sum(s.shares or 0 for s in available_snaps) if has_real_metrics else None,
        "subscribers_or_followers": sum(s.subscribers_or_followers or 0 for s in available_snaps) if has_real_metrics else None,
        "engagement_rate": None,
    }
    if has_real_metrics and totals["views"] and totals["views"] > 0:
        eng = (totals["likes"] or 0) + (totals["comments"] or 0) + (totals["shares"] or 0)
        totals["engagement_rate"] = round((eng / totals["views"]) * 100.0, 2)

    by_platform = {}
    for plat in ("youtube", "instagram", "tiktok", "facebook"):
        p_snaps = [s for s in latest_snaps if s.platform == plat]
        p_avail = [s for s in p_snaps if s.data_available]
        if p_avail:
            by_platform[plat] = {
                "available": True,
                "views": sum(s.views or 0 for s in p_avail),
                "likes": sum(s.likes or 0 for s in p_avail),
                "comments": sum(s.comments or 0 for s in p_avail),
                "shares": sum(s.shares or 0 for s in p_avail),
                "reason": "",
            }
        else:
            last_reason = p_snaps[-1].unavailability_reason if p_snaps else (
                f"Belum ada akun {plat.title()} yang terhubung atau data analitik belum disinkronkan dari API resmi."
            )
            by_platform[plat] = {
                "available": False,
                "views": None,
                "likes": None,
                "comments": None,
                "shares": None,
                "reason": last_reason,
            }

    return {
        "period_days": days,
        "has_real_metrics": has_real_metrics,
        "notice": (
            ""
            if has_real_metrics
            else "Data metrik platform ditampilkan sebagai N/A hingga akun media sosial terhubung dan izin Analytics/Insights resmi disetujui."
        ),
        "totals": totals,
        "upload_metrics": {
            "total_jobs": total_jobs,
            "published_jobs": published_jobs,
            "failed_jobs": failed_jobs,
            "success_rate_pct": success_rate,
            "failure_rate_pct": failure_rate,
        },
        "by_platform": by_platform,
        "snapshots": [
            {
                "date": s.snapshot_date.strftime("%Y-%m-%d"),
                "platform": s.platform,
                "views": s.views,
                "likes": s.likes,
                "comments": s.comments,
                "shares": s.shares,
                "available": s.data_available,
                "reason": s.unavailability_reason,
            }
            for s in snaps
        ],
    }


@router.post("/sync")
def sync_real_analytics(
    workspace_id: Optional[int] = Query(default=None),
    days: int = Query(default=28, ge=1, le=365),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """Pull authentic analytics from connected official APIs; records honest N/A reasons if unauthorized."""
    q = db.query(SocialAccount).filter(SocialAccount.is_active == True)
    if workspace_id:
        q = q.filter(SocialAccount.workspace_id == workspace_id)
    accounts = q.all()

    end_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    start_date = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    meta_cfg = db.query(ApiConfiguration).filter(ApiConfiguration.provider == "meta").first()
    gver = (meta_cfg.extra_config_json or {}).get("graph_api_version", "v22.0") if meta_cfg else "v22.0"

    synced = []
    for acct in accounts:
        try:
            token = upload_worker._ensure_fresh_access_token(db, acct)
        except Exception as exc:
            snap = AnalyticsSnapshot(
                workspace_id=acct.workspace_id,
                social_account_id=acct.id,
                platform=acct.platform,
                data_available=False,
                unavailability_reason=str(exc),
            )
            db.add(snap)
            synced.append({"account": acct.display_name, "platform": acct.platform, "available": False, "reason": str(exc)})
            continue

        if acct.platform == "youtube":
            res = yt_client.fetch_channel_analytics(token, start_date, end_date)
            snap = AnalyticsSnapshot(
                workspace_id=acct.workspace_id,
                social_account_id=acct.id,
                platform="youtube",
                views=res.get("views") if res.get("available") else None,
                likes=res.get("likes") if res.get("available") else None,
                comments=res.get("comments") if res.get("available") else None,
                shares=res.get("shares") if res.get("available") else None,
                subscribers_or_followers=res.get("subscribers_gained") if res.get("available") else None,
                data_available=bool(res.get("available")),
                unavailability_reason=res.get("reason", ""),
                raw_metrics_json=res.get("raw", {}),
            )
        elif acct.platform == "instagram":
            res = ig_client.fetch_instagram_insights(token, acct.external_account_id, graph_version=gver)
            snap = AnalyticsSnapshot(
                workspace_id=acct.workspace_id,
                social_account_id=acct.id,
                platform="instagram",
                data_available=bool(res.get("available")),
                unavailability_reason=res.get("reason", ""),
                raw_metrics_json=res.get("raw", {}),
            )
        elif acct.platform == "facebook":
            res = fb_client.fetch_page_insights(token, acct.external_account_id, graph_version=gver)
            snap = AnalyticsSnapshot(
                workspace_id=acct.workspace_id,
                social_account_id=acct.id,
                platform="facebook",
                data_available=bool(res.get("available")),
                unavailability_reason=res.get("reason", ""),
                raw_metrics_json=res.get("raw", {}),
            )
        else:
            snap = AnalyticsSnapshot(
                workspace_id=acct.workspace_id,
                social_account_id=acct.id,
                platform=acct.platform,
                data_available=False,
                unavailability_reason="TikTok Content Posting API tidak menyediakan metrik analitik detail tanpa scope Display/Research API tambahan.",
            )
        db.add(snap)
        synced.append({"account": acct.display_name, "platform": acct.platform, "available": snap.data_available, "reason": snap.unavailability_reason})

    db.commit()
    return {"synced_count": len(synced), "results": synced}
