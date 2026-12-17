"""Official Meta Facebook Graph API client (OAuth, Pages, Reels 3-step, Videos, Insights)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlencode

import httpx

DEFAULT_GRAPH_VERSION = "v22.0"

DEFAULT_META_SCOPES = (
    "pages_show_list,pages_read_engagement,pages_manage_posts,"
    "read_insights,instagram_basic,instagram_content_publish,instagram_manage_insights"
)


def build_meta_auth_url(
    app_id: str,
    redirect_uri: str,
    state: str,
    scopes: str = DEFAULT_META_SCOPES,
    graph_version: str = DEFAULT_GRAPH_VERSION,
) -> str:
    params = {
        "client_id": app_id,
        "redirect_uri": redirect_uri,
        "state": state,
        "scope": scopes,
        "response_type": "code",
    }
    return f"https://www.facebook.com/{graph_version}/dialog/oauth?{urlencode(params)}"


def exchange_meta_code_and_extend(
    app_id: str,
    app_secret: str,
    redirect_uri: str,
    code: str,
    graph_version: str = DEFAULT_GRAPH_VERSION,
) -> dict[str, Any]:
    """Exchange OAuth code for short-lived token, then upgrade to long-lived (~60-day) token."""
    token_url = f"https://graph.facebook.com/{graph_version}/oauth/access_token"
    with httpx.Client(timeout=30.0) as client:
        r1 = client.get(
            token_url,
            params={
                "client_id": app_id,
                "client_secret": app_secret,
                "redirect_uri": redirect_uri,
                "code": code,
            },
        )
        if r1.status_code != 200:
            raise RuntimeError(f"Meta OAuth code exchange gagal (HTTP {r1.status_code}): {r1.text[:300]}")
        short_token = r1.json()["access_token"]

        r2 = client.get(
            token_url,
            params={
                "grant_type": "fb_exchange_token",
                "client_id": app_id,
                "client_secret": app_secret,
                "fb_exchange_token": short_token,
            },
        )
        if r2.status_code == 200:
            long_data = r2.json()
            expires_in = int(long_data.get("expires_in", 60 * 86400))
            return {
                "access_token": long_data["access_token"],
                "expires_at": datetime.now(timezone.utc) + timedelta(seconds=expires_in),
            }
        return {
            "access_token": short_token,
            "expires_at": datetime.now(timezone.utc) + timedelta(hours=2),
        }


def list_managed_pages_and_instagram(
    user_access_token: str,
    graph_version: str = DEFAULT_GRAPH_VERSION,
) -> list[dict[str, Any]]:
    """Return all Facebook Pages managed by user along with linked Instagram Business accounts."""
    url = f"https://graph.facebook.com/{graph_version}/me/accounts"
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(
            url,
            params={
                "fields": "id,name,access_token,fan_count,picture{url},instagram_business_account{id,username,name,profile_picture_url,followers_count}",
                "access_token": user_access_token,
            },
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Gagal mengambil Facebook Pages (HTTP {resp.status_code}): {resp.text[:300]}")
        return resp.json().get("data", [])


def publish_facebook_reel(
    page_access_token: str,
    page_id: str,
    video_path: Path,
    description: str,
    scheduled_unix_ts: Optional[int] = None,
    graph_version: str = DEFAULT_GRAPH_VERSION,
    progress_callback: Optional[Callable[[float], None]] = None,
) -> dict[str, Any]:
    """Official 3-step Facebook Page Reels publishing flow."""
    if not video_path.exists():
        raise FileNotFoundError(f"File video tidak ditemukan: {video_path}")

    reels_url = f"https://graph.facebook.com/{graph_version}/{page_id}/video_reels"
    file_bytes = video_path.read_bytes()
    file_size = len(file_bytes)

    with httpx.Client(timeout=300.0) as client:
        # Step 1: start
        s1 = client.post(reels_url, data={"upload_phase": "start", "access_token": page_access_token})
        if s1.status_code not in (200, 201):
            raise RuntimeError(f"Facebook Reels start gagal (HTTP {s1.status_code}): {s1.text[:350]}")
        s1_data = s1.json()
        video_id = s1_data.get("video_id")
        upload_url = s1_data.get("upload_url")
        if not video_id or not upload_url:
            raise RuntimeError(f"Respons Facebook Reels start tidak lengkap: {s1_data}")
        if progress_callback:
            progress_callback(20.0)

        # Step 2: upload binary
        s2 = client.post(
            upload_url,
            headers={
                "Authorization": f"OAuth {page_access_token}",
                "offset": "0",
                "file_size": str(file_size),
                "Content-Type": "application/octet-stream",
            },
            content=file_bytes,
        )
        if s2.status_code not in (200, 201):
            raise RuntimeError(f"Upload biner Facebook Reels gagal (HTTP {s2.status_code}): {s2.text[:350]}")
        if progress_callback:
            progress_callback(80.0)

        # Step 3: finish
        finish_payload: dict[str, Any] = {
            "upload_phase": "finish",
            "video_id": video_id,
            "description": description[:2200],
            "video_state": "SCHEDULED" if scheduled_unix_ts else "PUBLISHED",
            "access_token": page_access_token,
        }
        if scheduled_unix_ts:
            finish_payload["scheduled_publish_time"] = str(scheduled_unix_ts)

        s3 = client.post(reels_url, data=finish_payload)
        if s3.status_code not in (200, 201):
            raise RuntimeError(f"Facebook Reels finish gagal (HTTP {s3.status_code}): {s3.text[:350]}")
        if progress_callback:
            progress_callback(100.0)

        return {
            "video_id": video_id,
            "post_url": f"https://www.facebook.com/reel/{video_id}",
            "state": "SCHEDULED" if scheduled_unix_ts else "PUBLISHED",
            "raw": s3.json(),
        }


def publish_facebook_video(
    page_access_token: str,
    page_id: str,
    video_path: Path,
    title: str,
    description: str,
    scheduled_unix_ts: Optional[int] = None,
    graph_version: str = DEFAULT_GRAPH_VERSION,
) -> dict[str, Any]:
    """Upload regular Facebook Page Video via Graph API."""
    if not video_path.exists():
        raise FileNotFoundError(f"File video tidak ditemukan: {video_path}")
    url = f"https://graph-video.facebook.com/{graph_version}/{page_id}/videos"
    data: dict[str, Any] = {
        "title": title[:255],
        "description": description[:5000],
        "access_token": page_access_token,
    }
    if scheduled_unix_ts:
        data["published"] = "false"
        data["scheduled_publish_time"] = str(scheduled_unix_ts)

    with httpx.Client(timeout=300.0) as client:
        with video_path.open("rb") as f:
            resp = client.post(url, data=data, files={"source": (video_path.name, f, "video/mp4")})
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"Upload Facebook Video gagal (HTTP {resp.status_code}): {resp.text[:350]}")
        vid = resp.json().get("id", "")
        return {
            "video_id": vid,
            "post_url": f"https://www.facebook.com/{page_id}/videos/{vid}" if vid else "",
            "state": "SCHEDULED" if scheduled_unix_ts else "PUBLISHED",
            "raw": resp.json(),
        }


def fetch_page_insights(
    page_access_token: str,
    page_id: str,
    graph_version: str = DEFAULT_GRAPH_VERSION,
) -> dict[str, Any]:
    url = f"https://graph.facebook.com/{graph_version}/{page_id}/insights"
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(
            url,
            params={"metric": "page_impressions,page_post_engagements,page_video_views", "period": "day", "access_token": page_access_token},
        )
        if resp.status_code != 200:
            return {"available": False, "reason": f"Facebook Page Insights API HTTP {resp.status_code}: {resp.text[:250]}"}
        return {"available": True, "raw": resp.json()}
