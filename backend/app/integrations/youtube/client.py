"""Official YouTube Data API v3 & YouTube Analytics API client (OAuth 2.0 + Resumable Upload)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlencode

import httpx

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
YT_API_BASE = "https://www.googleapis.com/youtube/v3"
YT_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
YT_THUMB_UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
YT_ANALYTICS_URL = "https://youtubeanalytics.googleapis.com/v2/reports"

DEFAULT_YOUTUBE_SCOPES = (
    "https://www.googleapis.com/auth/youtube.upload "
    "https://www.googleapis.com/auth/youtube.readonly "
    "https://www.googleapis.com/auth/youtube.force-ssl "
    "https://www.googleapis.com/auth/yt-analytics.readonly"
)


def build_auth_url(
    client_id: str,
    redirect_uri: str,
    state: str,
    code_challenge: str,
    scopes: str = DEFAULT_YOUTUBE_SCOPES,
) -> str:
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": scopes,
        "access_type": "offline",
        "prompt": "select_account consent",
        "include_granted_scopes": "true",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def exchange_code_for_tokens(
    client_id: str,
    client_secret: str,
    redirect_uri: str,
    code: str,
    code_verifier: str,
) -> dict[str, Any]:
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "code": code,
                "code_verifier": code_verifier,
                "grant_type": "authorization_code",
            },
        )
        if resp.status_code != 200:
            raise RuntimeError(f"YouTube token exchange gagal (HTTP {resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        expires_in = int(data.get("expires_in", 3600))
        data["expires_at"] = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        return data


def refresh_access_token(client_id: str, client_secret: str, refresh_token: str) -> dict[str, Any]:
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        if resp.status_code != 200:
            raise RuntimeError(f"YouTube token refresh gagal (HTTP {resp.status_code}): {resp.text[:300]}")
        data = resp.json()
        expires_in = int(data.get("expires_in", 3600))
        data["expires_at"] = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        return data


def list_authorized_channels(access_token: str) -> list[dict[str, Any]]:
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(
            f"{YT_API_BASE}/channels",
            params={"part": "snippet,statistics,status", "mine": "true"},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Gagal mengambil channel YouTube (HTTP {resp.status_code}): {resp.text[:300]}")
        return resp.json().get("items", [])


def list_playlists(access_token: str, channel_id: Optional[str] = None) -> list[dict[str, Any]]:
    params: dict[str, Any] = {"part": "snippet,status", "maxResults": 50}
    if channel_id:
        params["channelId"] = channel_id
    else:
        params["mine"] = "true"
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(
            f"{YT_API_BASE}/playlists",
            params=params,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Gagal mengambil playlist YouTube (HTTP {resp.status_code}): {resp.text[:300]}")
        return resp.json().get("items", [])


def check_video_exists(access_token: str, video_id: str) -> Optional[dict[str, Any]]:
    """Verify if a video ID already exists on YouTube before retrying."""
    if not video_id:
        return None
    with httpx.Client(timeout=20.0) as client:
        resp = client.get(
            f"{YT_API_BASE}/videos",
            params={"part": "snippet,status,processingDetails", "id": video_id},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if resp.status_code == 200:
            items = resp.json().get("items", [])
            return items[0] if items else None
    return None


def resumable_upload_video(
    access_token: str,
    video_path: Path,
    title: str,
    description: str,
    tags: list[str],
    category_id: str = "22",
    privacy_status: str = "private",
    made_for_kids: bool = False,
    publish_at_iso: Optional[str] = None,
    progress_callback: Optional[Callable[[float], None]] = None,
    existing_session_uri: Optional[str] = None,
    chunk_size: int = 8 * 1024 * 1024,
) -> dict[str, Any]:
    """Perform official YouTube Data API v3 2-step resumable upload."""
    if not video_path.exists():
        raise FileNotFoundError(f"File video tidak ditemukan: {video_path}")

    file_size = video_path.stat().st_size
    status_body: dict[str, Any] = {
        "privacyStatus": "private" if publish_at_iso else privacy_status,
        "selfDeclaredMadeForKids": made_for_kids,
    }
    if publish_at_iso:
        status_body["publishAt"] = publish_at_iso

    metadata = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": tags[:500] if tags else [],
            "categoryId": category_id or "22",
        },
        "status": status_body,
    }

    with httpx.Client(timeout=300.0) as client:
        session_uri = existing_session_uri
        if not session_uri:
            init_resp = client.post(
                YT_UPLOAD_URL,
                params={"uploadType": "resumable", "part": "snippet,status"},
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json; charset=UTF-8",
                    "X-Upload-Content-Length": str(file_size),
                    "X-Upload-Content-Type": "video/*",
                },
                json=metadata,
            )
            if init_resp.status_code not in (200, 201):
                raise RuntimeError(f"Inisialisasi resumable upload YouTube gagal (HTTP {init_resp.status_code}): {init_resp.text[:400]}")
            session_uri = init_resp.headers.get("Location")
            if not session_uri:
                raise RuntimeError("YouTube tidak mengembalikan Location session URI.")

        offset = 0
        final_data: Optional[dict[str, Any]] = None
        with video_path.open("rb") as f:
            while offset < file_size:
                chunk = f.read(chunk_size)
                if not chunk:
                    break
                end_byte = offset + len(chunk) - 1
                put_resp = client.put(
                    session_uri,
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Content-Length": str(len(chunk)),
                        "Content-Range": f"bytes {offset}-{end_byte}/{file_size}",
                        "Content-Type": "video/*",
                    },
                    content=chunk,
                )
                if put_resp.status_code in (200, 201):
                    final_data = put_resp.json()
                    if progress_callback:
                        progress_callback(100.0)
                    break
                elif put_resp.status_code == 308:
                    offset = end_byte + 1
                    if progress_callback:
                        progress_callback(round((offset / file_size) * 100.0, 2))
                else:
                    raise RuntimeError(f"Chunk upload YouTube gagal (HTTP {put_resp.status_code}): {put_resp.text[:400]}")

        if not final_data:
            raise RuntimeError("Upload YouTube selesai tanpa respons video metadata.")

        video_id = final_data.get("id", "")
        actual_privacy = final_data.get("status", {}).get("privacyStatus", "unknown")
        notice = ""
        if privacy_status == "public" and actual_privacy != "public" and not publish_at_iso:
            notice = (
                f"PERHATIAN: Status privasi aktual dari YouTube adalah '{actual_privacy}' (bukan 'public'). "
                "Ini biasanya terjadi pada proyek Google Cloud API yang belum lolos YouTube Compliance Audit."
            )

        return {
            "video_id": video_id,
            "video_url": f"https://www.youtube.com/watch?v={video_id}" if video_id else "",
            "actual_privacy_status": actual_privacy,
            "session_uri": session_uri,
            "notice": notice,
            "raw": final_data,
        }


def upload_thumbnail_detail(access_token: str, video_id: str, thumb_path: Path) -> tuple[bool, str]:
    if not thumb_path.exists():
        return False, "File thumbnail tidak ditemukan."
    mime = "image/png" if thumb_path.suffix.lower() == ".png" else "image/jpeg"
    with httpx.Client(timeout=60.0) as client:
        resp = client.post(
            YT_THUMB_UPLOAD_URL,
            params={"videoId": video_id},
            headers={"Authorization": f"Bearer {access_token}", "Content-Type": mime},
            content=thumb_path.read_bytes(),
        )
        if resp.status_code in (200, 201):
            return True, "Thumbnail berhasil dipasang di YouTube."
        return False, f"YouTube Thumbnail API HTTP {resp.status_code}: {resp.text[:300]}"


def upload_thumbnail(access_token: str, video_id: str, thumb_path: Path) -> bool:
    ok, _ = upload_thumbnail_detail(access_token, video_id, thumb_path)
    return ok


def add_video_to_playlist(access_token: str, playlist_id: str, video_id: str) -> bool:
    with httpx.Client(timeout=30.0) as client:
        resp = client.post(
            f"{YT_API_BASE}/playlistItems",
            params={"part": "snippet"},
            headers={"Authorization": f"Bearer {access_token}"},
            json={
                "snippet": {
                    "playlistId": playlist_id,
                    "resourceId": {"kind": "youtube#video", "videoId": video_id},
                }
            },
        )
        return resp.status_code in (200, 201)


def fetch_channel_analytics(
    access_token: str,
    start_date: str,
    end_date: str,
) -> dict[str, Any]:
    """Fetch real YouTube Analytics API metrics for the authorized channel."""
    with httpx.Client(timeout=30.0) as client:
        resp = client.get(
            YT_ANALYTICS_URL,
            params={
                "ids": "channel==MINE",
                "startDate": start_date,
                "endDate": end_date,
                "metrics": "views,likes,comments,shares,subscribersGained",
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if resp.status_code != 200:
            return {
                "available": False,
                "reason": f"YouTube Analytics API HTTP {resp.status_code}: {resp.text[:250]}",
            }
        data = resp.json()
        rows = data.get("rows", [])
        if not rows:
            return {"available": True, "views": 0, "likes": 0, "comments": 0, "shares": 0, "subscribers_gained": 0}
        r = rows[0]
        return {
            "available": True,
            "views": int(r[0]),
            "likes": int(r[1]),
            "comments": int(r[2]),
            "shares": int(r[3]),
            "subscribers_gained": int(r[4]),
            "raw": data,
        }
