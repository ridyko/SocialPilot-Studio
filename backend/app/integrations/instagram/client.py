"""Official Meta Instagram Graph API client (Reels Resumable Upload, URL validation, Polling, Insights)."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlparse

import httpx

DEFAULT_GRAPH_VERSION = "v22.0"


def _is_localhost_url(url: str) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    return host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"} or host.endswith(".local")


def check_publishing_limit(access_token: str, ig_user_id: str, graph_version: str = DEFAULT_GRAPH_VERSION) -> dict[str, Any]:
    url = f"https://graph.facebook.com/{graph_version}/{ig_user_id}/content_publishing_limit"
    with httpx.Client(timeout=20.0) as client:
        resp = client.get(url, params={"fields": "config,quota_usage", "access_token": access_token})
        if resp.status_code != 200:
            return {"available": False, "error": resp.text[:250]}
        data = resp.json().get("data", [])
        return {"available": True, "limit": data[0] if data else {}}


def verify_account_eligibility(access_token: str, ig_user_id: str, graph_version: str = DEFAULT_GRAPH_VERSION) -> dict[str, Any]:
    url = f"https://graph.facebook.com/{graph_version}/{ig_user_id}"
    with httpx.Client(timeout=20.0) as client:
        resp = client.get(
            url,
            params={
                "fields": "id,username,name,account_type,followers_count,media_count,profile_picture_url",
                "access_token": access_token,
            },
        )
        if resp.status_code != 200:
            return {"eligible": False, "reason": f"Meta API HTTP {resp.status_code}: {resp.text[:250]}"}
        info = resp.json()
        acct_type = info.get("account_type", "BUSINESS")
        eligible = acct_type.upper() in {"BUSINESS", "MEDIA_CREATOR", "CREATOR"}
        return {"eligible": eligible, "account_type": acct_type, "info": info}


def create_resumable_reels_container_and_upload(
    access_token: str,
    ig_user_id: str,
    video_path: Path,
    caption: str,
    cover_url: Optional[str] = None,
    share_to_feed: bool = True,
    graph_version: str = DEFAULT_GRAPH_VERSION,
    progress_callback: Optional[Callable[[float], None]] = None,
) -> dict[str, Any]:
    """Upload Instagram Reel using official Meta Resumable Upload Protocol (no public URL needed for local file)."""
    if not video_path.exists():
        raise FileNotFoundError(f"File video tidak ditemukan: {video_path}")

    base = f"https://graph.facebook.com/{graph_version}/{ig_user_id}/media"
    params: dict[str, Any] = {
        "media_type": "REELS",
        "upload_type": "resumable",
        "caption": caption[:2200],
        "share_to_feed": "true" if share_to_feed else "false",
        "access_token": access_token,
    }
    if cover_url:
        if _is_localhost_url(cover_url):
            raise ValueError("cover_url tidak boleh menggunakan localhost karena server Meta tidak dapat mengaksesnya.")
        params["cover_url"] = cover_url

    file_bytes = video_path.read_bytes()
    file_size = len(file_bytes)

    with httpx.Client(timeout=300.0) as client:
        init_resp = client.post(base, data=params)
        if init_resp.status_code not in (200, 201):
            raise RuntimeError(f"Gagal membuat container Instagram Reels (HTTP {init_resp.status_code}): {init_resp.text[:350]}")
        init_data = init_resp.json()
        container_id = init_data.get("id")
        upload_uri = init_data.get("uri")
        if not container_id or not upload_uri:
            raise RuntimeError(f"Respons container Instagram tidak lengkap: {init_data}")

        if progress_callback:
            progress_callback(20.0)

        up_resp = client.post(
            upload_uri,
            headers={
                "Authorization": f"OAuth {access_token}",
                "offset": "0",
                "file_size": str(file_size),
                "Content-Type": "application/octet-stream",
            },
            content=file_bytes,
        )
        if up_resp.status_code not in (200, 201):
            raise RuntimeError(f"Gagal mengunggah biner video ke Meta rupload (HTTP {up_resp.status_code}): {up_resp.text[:350]}")

        if progress_callback:
            progress_callback(70.0)

    return {"container_id": container_id, "upload_uri": upload_uri}


def create_url_media_container(
    access_token: str,
    ig_user_id: str,
    media_type: str,  # REELS, VIDEO, IMAGE
    public_media_url: str,
    caption: str,
    cover_url: Optional[str] = None,
    graph_version: str = DEFAULT_GRAPH_VERSION,
) -> str:
    """Create URL-based Instagram container; strictly rejects localhost URLs."""
    if not public_media_url or not public_media_url.startswith("https://") or _is_localhost_url(public_media_url):
        raise ValueError(
            "Instagram URL-based publishing membutuhkan URL HTTPS publik yang dapat diakses server Meta "
            "(bukan localhost/127.0.0.1). Konfigurasikan PUBLIC_MEDIA_BASE_URL di Settings atau gunakan Resumable Upload untuk Reels."
        )
    url = f"https://graph.facebook.com/{graph_version}/{ig_user_id}/media"
    data: dict[str, Any] = {
        "caption": caption[:2200],
        "access_token": access_token,
    }
    if media_type.upper() == "IMAGE":
        data["image_url"] = public_media_url
    else:
        data["media_type"] = media_type.upper()
        data["video_url"] = public_media_url
        if cover_url and not _is_localhost_url(cover_url):
            data["cover_url"] = cover_url

    with httpx.Client(timeout=60.0) as client:
        resp = client.post(url, data=data)
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"Gagal membuat container media Instagram (HTTP {resp.status_code}): {resp.text[:350]}")
        return resp.json()["id"]


def poll_container_status(
    access_token: str,
    container_id: str,
    graph_version: str = DEFAULT_GRAPH_VERSION,
    max_attempts: int = 30,
    delay_sec: float = 5.0,
) -> dict[str, Any]:
    url = f"https://graph.facebook.com/{graph_version}/{container_id}"
    with httpx.Client(timeout=30.0) as client:
        for _ in range(max_attempts):
            resp = client.get(url, params={"fields": "status_code,status", "access_token": access_token})
            if resp.status_code != 200:
                raise RuntimeError(f"Gagal memeriksa status container Instagram (HTTP {resp.status_code}): {resp.text[:300]}")
            data = resp.json()
            code = data.get("status_code", "")
            if code == "FINISHED":
                return data
            if code in {"ERROR", "EXPIRED"}:
                raise RuntimeError(f"Pemrosesan container Instagram gagal ({code}): {data.get('status', '')}")
            time.sleep(delay_sec)
    raise TimeoutError("Timeout menunggu pemrosesan container Instagram (IN_PROGRESS terlalu lama).")


def publish_container(
    access_token: str,
    ig_user_id: str,
    container_id: str,
    graph_version: str = DEFAULT_GRAPH_VERSION,
) -> dict[str, Any]:
    url = f"https://graph.facebook.com/{graph_version}/{ig_user_id}/media_publish"
    with httpx.Client(timeout=60.0) as client:
        resp = client.post(url, data={"creation_id": container_id, "access_token": access_token})
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"Gagal mempublikasikan container Instagram (HTTP {resp.status_code}): {resp.text[:350]}")
        media_id = resp.json().get("id", "")

        permalink = ""
        if media_id:
            p_resp = client.get(
                f"https://graph.facebook.com/{graph_version}/{media_id}",
                params={"fields": "id,permalink", "access_token": access_token},
            )
            if p_resp.status_code == 200:
                permalink = p_resp.json().get("permalink", "")

        return {"media_id": media_id, "permalink": permalink}


def fetch_instagram_insights(
    access_token: str,
    ig_user_id: str,
    graph_version: str = DEFAULT_GRAPH_VERSION,
) -> dict[str, Any]:
    url = f"https://graph.facebook.com/{graph_version}/{ig_user_id}/insights"
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(
            url,
            params={"metric": "reach,accounts_engaged,total_interactions", "period": "day", "metric_type": "total_value", "access_token": access_token},
        )
        if resp.status_code != 200:
            return {"available": False, "reason": f"Instagram Insights API HTTP {resp.status_code}: {resp.text[:250]}"}
        return {"available": True, "raw": resp.json()}
