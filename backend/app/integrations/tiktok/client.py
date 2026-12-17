"""Official TikTok Content Posting API v2 client (OAuth PKCE, Creator Info, Direct Post, Inbox Draft)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlencode

import httpx

TIKTOK_AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
TIKTOK_TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
TIKTOK_API_BASE = "https://open.tiktokapis.com/v2"

DEFAULT_TIKTOK_SCOPES = "user.info.basic,video.upload,video.publish"


def build_tiktok_auth_url(
    client_key: str,
    redirect_uri: str,
    state: str,
    code_challenge: str,
    scopes: str = DEFAULT_TIKTOK_SCOPES,
) -> str:
    params = {
        "client_key": client_key,
        "scope": scopes,
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{TIKTOK_AUTH_URL}?{urlencode(params)}"


def exchange_tiktok_code(
    client_key: str,
    client_secret: str,
    redirect_uri: str,
    code: str,
    code_verifier: str,
) -> dict[str, Any]:
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(
            TIKTOK_TOKEN_URL,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={
                "client_key": client_key,
                "client_secret": client_secret,
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
                "code_verifier": code_verifier,
            },
        )
        if resp.status_code != 200:
            raise RuntimeError(f"TikTok token exchange gagal (HTTP {resp.status_code}): {resp.text[:350]}")
        data = resp.json()
        if "error" in data and data["error"]:
            raise RuntimeError(f"TikTok OAuth error: {data}")
        expires_in = int(data.get("expires_in", 86400))
        refresh_expires_in = int(data.get("refresh_expires_in", 365 * 86400))
        data["expires_at"] = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        data["refresh_expires_at"] = datetime.now(timezone.utc) + timedelta(seconds=refresh_expires_in)
        return data


def refresh_tiktok_token(client_key: str, client_secret: str, refresh_token: str) -> dict[str, Any]:
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(
            TIKTOK_TOKEN_URL,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={
                "client_key": client_key,
                "client_secret": client_secret,
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
        )
        if resp.status_code != 200:
            raise RuntimeError(f"TikTok token refresh gagal (HTTP {resp.status_code}): {resp.text[:350]}")
        data = resp.json()
        expires_in = int(data.get("expires_in", 86400))
        data["expires_at"] = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        return data


def get_user_info(access_token: str) -> dict[str, Any]:
    with httpx.Client(timeout=20.0) as client:
        resp = client.get(
            f"{TIKTOK_API_BASE}/user/info/",
            params={"fields": "open_id,union_id,avatar_url,display_name,username"},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Gagal mengambil profil TikTok (HTTP {resp.status_code}): {resp.text[:300]}")
        return resp.json().get("data", {}).get("user", {})


def query_creator_info(access_token: str) -> dict[str, Any]:
    """Mandatory TikTok Creator Info Query before Direct Post."""
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            f"{TIKTOK_API_BASE}/post/publish/creator_info/query/",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            json={},
        )
        if resp.status_code != 200:
            raise RuntimeError(f"TikTok creator_info query gagal (HTTP {resp.status_code}): {resp.text[:300]}")
        payload = resp.json()
        err = payload.get("error", {})
        if err.get("code") and err.get("code") != "ok":
            raise RuntimeError(f"TikTok creator_info error ({err.get('code')}): {err.get('message')}")
        return payload.get("data", {})


def upload_video_to_tiktok(
    access_token: str,
    video_path: Path,
    mode: str,  # "direct" or "inbox"
    title: str,
    privacy_level: str,
    disable_comment: bool = False,
    disable_duet: bool = False,
    disable_stitch: bool = False,
    brand_content_toggle: bool = False,
    brand_organic_toggle: bool = False,
    progress_callback: Optional[Callable[[float], None]] = None,
) -> dict[str, Any]:
    """Upload video using TikTok Content Posting API v2 (FILE_UPLOAD)."""
    if not video_path.exists():
        raise FileNotFoundError(f"File video tidak ditemukan: {video_path}")

    file_size = video_path.stat().st_size
    chunk_size = min(file_size, 10 * 1024 * 1024)
    total_chunks = max(1, (file_size + chunk_size - 1) // chunk_size)

    source_info = {
        "source": "FILE_UPLOAD",
        "video_size": file_size,
        "chunk_size": chunk_size,
        "total_chunk_count": total_chunks,
    }

    if mode == "direct":
        endpoint = f"{TIKTOK_API_BASE}/post/publish/video/init/"
        body: dict[str, Any] = {
            "post_info": {
                "title": title[:2200],
                "privacy_level": privacy_level,
                "disable_comment": disable_comment,
                "disable_duet": disable_duet,
                "disable_stitch": disable_stitch,
                "brand_content_toggle": brand_content_toggle,
                "brand_organic_toggle": brand_organic_toggle,
            },
            "source_info": source_info,
        }
    else:
        endpoint = f"{TIKTOK_API_BASE}/post/publish/inbox/video/init/"
        body = {"source_info": source_info}

    with httpx.Client(timeout=300.0) as client:
        init_resp = client.post(
            endpoint,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            json=body,
        )
        if init_resp.status_code != 200:
            raise RuntimeError(f"TikTok publish init gagal (HTTP {init_resp.status_code}): {init_resp.text[:350]}")
        init_json = init_resp.json()
        err = init_json.get("error", {})
        if err.get("code") and err.get("code") != "ok":
            raise RuntimeError(f"TikTok API menolak init ({err.get('code')}): {err.get('message')}")

        data = init_json.get("data", {})
        publish_id = data.get("publish_id")
        upload_url = data.get("upload_url")
        if not publish_id or not upload_url:
            raise RuntimeError(f"Respons TikTok init tidak lengkap: {init_json}")

        offset = 0
        with video_path.open("rb") as f:
            while offset < file_size:
                chunk = f.read(chunk_size)
                if not chunk:
                    break
                end_byte = offset + len(chunk) - 1
                put_resp = client.put(
                    upload_url,
                    headers={
                        "Content-Type": "video/mp4",
                        "Content-Length": str(len(chunk)),
                        "Content-Range": f"bytes {offset}-{end_byte}/{file_size}",
                    },
                    content=chunk,
                )
                if put_resp.status_code not in (200, 201, 206):
                    raise RuntimeError(f"TikTok chunk upload gagal (HTTP {put_resp.status_code}): {put_resp.text[:350]}")
                offset = end_byte + 1
                if progress_callback:
                    progress_callback(round((offset / file_size) * 100.0, 2))

        return {"publish_id": publish_id, "mode": mode}


def fetch_publish_status(access_token: str, publish_id: str) -> dict[str, Any]:
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            f"{TIKTOK_API_BASE}/post/publish/status/fetch/",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
            json={"publish_id": publish_id},
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Gagal memeriksa status publish TikTok (HTTP {resp.status_code}): {resp.text[:300]}")
        return resp.json().get("data", {})
