"""OAuth 2.0 (PKCE + State) & Social Accounts / Channel Management API for YouTube, Meta (IG/FB), and TikTok."""
from __future__ import annotations

import secrets
import time
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import quote, urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.integrations.facebook import client as fb_client
from app.integrations.instagram import client as ig_client
from app.integrations.tiktok import client as tt_client
from app.integrations.youtube import client as yt_client
from app.models import ApiConfiguration, OAuthToken, SocialAccount, User, Workspace
from app.security.auth import get_current_user, log_audit
from app.security.crypto import decrypt_secret, encrypt_secret, generate_pkce_pair

router = APIRouter(prefix="/api/v1", tags=["oauth-accounts"])

# In-memory OAuth state store with 10-minute TTL: state -> {provider, workspace_id, user_id, code_verifier, created_at}
_OAUTH_STATES: dict[str, dict] = {}


def _cleanup_states() -> None:
    cutoff = time.time() - 600
    expired = [k for k, v in _OAUTH_STATES.items() if v["created_at"] < cutoff]
    for k in expired:
        _OAUTH_STATES.pop(k, None)


def _get_provider_cfg(db: Session, provider: str) -> tuple[ApiConfiguration, str]:
    cfg = db.query(ApiConfiguration).filter(ApiConfiguration.provider == provider).first()
    if not cfg or not cfg.client_id or not cfg.client_secret_enc:
        raise HTTPException(
            status_code=400,
            detail=f"Kredensial API untuk '{provider}' belum dikonfigurasi. Lengkapi di halaman API Configuration terlebih dahulu.",
        )
    secret = decrypt_secret(cfg.client_secret_enc)
    if not secret:
        raise HTTPException(status_code=500, detail=f"Gagal mendekripsi Client Secret untuk '{provider}'.")
    return cfg, secret


@router.get("/oauth/{provider}/start")
def oauth_start(
    provider: str,
    request: Request,
    workspace_id: int = Query(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    _cleanup_states()
    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace tidak ditemukan.")

    norm_provider = "meta" if provider in ("instagram", "facebook", "meta") else provider
    cfg, _secret = _get_provider_cfg(db, norm_provider)

    # Preserve caller frontend origin (e.g. localhost:5173 or localhost:5174) for post-OAuth redirect
    origin = request.headers.get("origin") or ""
    if not origin and request.headers.get("referer"):
        from urllib.parse import urlparse
        p = urlparse(request.headers["referer"])
        if p.scheme and p.netloc:
            origin = f"{p.scheme}://{p.netloc}"

    state = secrets.token_urlsafe(32)
    verifier, challenge = generate_pkce_pair()
    _OAUTH_STATES[state] = {
        "provider": norm_provider,
        "workspace_id": ws.id,
        "user_id": user.id,
        "code_verifier": verifier,
        "frontend_origin": origin,
        "created_at": time.time(),
    }

    if norm_provider == "youtube":
        auth_url = yt_client.build_auth_url(
            client_id=cfg.client_id,
            redirect_uri=cfg.redirect_uri,
            state=state,
            code_challenge=challenge,
            scopes=cfg.scopes or yt_client.DEFAULT_YOUTUBE_SCOPES,
        )
    elif norm_provider == "meta":
        gver = (cfg.extra_config_json or {}).get("graph_api_version", "v22.0")
        auth_url = fb_client.build_meta_auth_url(
            app_id=cfg.client_id,
            redirect_uri=cfg.redirect_uri,
            state=state,
            scopes=cfg.scopes or fb_client.DEFAULT_META_SCOPES,
            graph_version=gver,
        )
    elif norm_provider == "tiktok":
        auth_url = tt_client.build_tiktok_auth_url(
            client_key=cfg.client_id,
            redirect_uri=cfg.redirect_uri,
            state=state,
            code_challenge=challenge,
            scopes=cfg.scopes or tt_client.DEFAULT_TIKTOK_SCOPES,
        )
    else:
        raise HTTPException(status_code=400, detail=f"Provider OAuth tidak dikenal: {provider}")

    return {"auth_url": auth_url, "provider": norm_provider, "state": state}


@router.get("/oauth/{provider}/callback")
def oauth_callback(
    provider: str,
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    front_accounts = f"{settings.FRONTEND_URL.rstrip('/')}/?page=accounts"

    if error:
        return RedirectResponse(url=f"{front_accounts}&oauth_error={error}")
    if not code or not state or state not in _OAUTH_STATES:
        return RedirectResponse(url=f"{front_accounts}&oauth_error=invalid_or_expired_state")

    st = _OAUTH_STATES.pop(state)
    norm_provider = st["provider"]
    ws_id = st["workspace_id"]
    user_id = st["user_id"]
    verifier = st["code_verifier"]
    if st.get("frontend_origin"):
        front_accounts = f"{st['frontend_origin'].rstrip('/')}/?page=accounts"

    try:
        cfg, secret = _get_provider_cfg(db, norm_provider)
        connected_count = 0

        if norm_provider == "youtube":
            tok_data = yt_client.exchange_code_for_tokens(cfg.client_id, secret, cfg.redirect_uri, code, verifier)
            access_token = tok_data["access_token"]
            refresh_token = tok_data.get("refresh_token")
            channels = yt_client.list_authorized_channels(access_token)
            for ch in channels:
                ch_id = ch["id"]
                snip = ch.get("snippet", {})
                stats = ch.get("statistics", {})
                acct = _upsert_account(
                    db=db,
                    workspace_id=ws_id,
                    platform="youtube",
                    external_id=ch_id,
                    username=snip.get("customUrl", ""),
                    display_name=snip.get("title", ch_id),
                    avatar_url=snip.get("thumbnails", {}).get("default", {}).get("url", ""),
                    account_type="channel",
                    eligibility="eligible",
                    audit_status=cfg.audit_status,
                    capabilities={"subscribers": stats.get("subscriberCount"), "videos": stats.get("videoCount")},
                    access_token=access_token,
                    refresh_token=refresh_token,
                    scopes=tok_data.get("scope", cfg.scopes),
                    expires_at=tok_data.get("expires_at"),
                )
                connected_count += 1

        elif norm_provider == "meta":
            gver = (cfg.extra_config_json or {}).get("graph_api_version", "v22.0")
            tok_data = fb_client.exchange_meta_code_and_extend(cfg.client_id, secret, cfg.redirect_uri, code, graph_version=gver)
            user_token = tok_data["access_token"]
            pages = fb_client.list_managed_pages_and_instagram(user_token, graph_version=gver)
            for p in pages:
                page_token = p.get("access_token", user_token)
                _upsert_account(
                    db=db,
                    workspace_id=ws_id,
                    platform="facebook",
                    external_id=p["id"],
                    username=p.get("name", ""),
                    display_name=p.get("name", p["id"]),
                    avatar_url=p.get("picture", {}).get("data", {}).get("url", ""),
                    account_type="page",
                    eligibility="eligible",
                    audit_status=cfg.app_review_status,
                    capabilities={"fan_count": p.get("fan_count")},
                    access_token=page_token,
                    refresh_token=None,
                    scopes=cfg.scopes,
                    expires_at=tok_data.get("expires_at"),
                )
                connected_count += 1

                ig_acct = p.get("instagram_business_account")
                if ig_acct and ig_acct.get("id"):
                    elig = ig_client.verify_account_eligibility(page_token, ig_acct["id"], graph_version=gver)
                    limit_info = ig_client.check_publishing_limit(page_token, ig_acct["id"], graph_version=gver)
                    _upsert_account(
                        db=db,
                        workspace_id=ws_id,
                        platform="instagram",
                        external_id=ig_acct["id"],
                        username=ig_acct.get("username", ""),
                        display_name=ig_acct.get("name") or ig_acct.get("username", ig_acct["id"]),
                        avatar_url=ig_acct.get("profile_picture_url", ""),
                        account_type=elig.get("account_type", "BUSINESS"),
                        eligibility="eligible" if elig.get("eligible") else "ineligible",
                        audit_status=cfg.app_review_status,
                        capabilities={"followers": ig_acct.get("followers_count")},
                        quota_info=limit_info,
                        access_token=page_token,
                        refresh_token=None,
                        scopes=cfg.scopes,
                        expires_at=tok_data.get("expires_at"),
                    )
                    connected_count += 1

        elif norm_provider == "tiktok":
            tok_data = tt_client.exchange_tiktok_code(cfg.client_id, secret, cfg.redirect_uri, code, verifier)
            access_token = tok_data["access_token"]
            refresh_token = tok_data.get("refresh_token")
            profile = tt_client.get_user_info(access_token)
            try:
                creator_info = tt_client.query_creator_info(access_token)
            except Exception as exc:
                creator_info = {"error": str(exc)}
            _upsert_account(
                db=db,
                workspace_id=ws_id,
                platform="tiktok",
                external_id=profile.get("open_id") or tok_data.get("open_id", "tiktok_user"),
                username=profile.get("username", ""),
                display_name=profile.get("display_name") or profile.get("username", "TikTok Creator"),
                avatar_url=profile.get("avatar_url", ""),
                account_type="creator",
                eligibility="direct_post_audited" if cfg.audit_status == "approved" else "inbox_or_self_only",
                audit_status=cfg.audit_status,
                capabilities={"creator_info": creator_info},
                access_token=access_token,
                refresh_token=refresh_token,
                scopes=tok_data.get("scope", cfg.scopes),
                expires_at=tok_data.get("expires_at"),
                refresh_expires_at=tok_data.get("refresh_expires_at"),
            )
            connected_count += 1

        db.commit()
        if connected_count == 0:
            msg = (
                "Akun Google yang dipilih tidak memiliki channel YouTube. "
                "Pada layar 'Pilih akun atau akun bisnis', pilih Brand Account / nama channel-nya "
                "(bukan profil email yang belum punya channel)."
                if norm_provider == "youtube"
                else f"Tidak ditemukan akun {norm_provider.title()} yang memenuhi syarat pada login ini."
            )
            return RedirectResponse(url=f"{front_accounts}&oauth_error={quote(msg)}")

        log_audit(db, action=f"oauth.{norm_provider}.connected", user_id=user_id, workspace_id=ws_id, details={"accounts": connected_count})
        return RedirectResponse(url=f"{front_accounts}&oauth_success={norm_provider}&count={connected_count}")
    except Exception as exc:
        return RedirectResponse(url=f"{front_accounts}&oauth_error={quote(str(exc)[:180])}")


def _upsert_account(
    db: Session,
    workspace_id: int,
    platform: str,
    external_id: str,
    username: str,
    display_name: str,
    avatar_url: str,
    account_type: str,
    eligibility: str,
    audit_status: str,
    capabilities: dict,
    access_token: str,
    refresh_token: Optional[str],
    scopes: str,
    expires_at: Optional[datetime],
    refresh_expires_at: Optional[datetime] = None,
    quota_info: Optional[dict] = None,
) -> SocialAccount:
    acct = (
        db.query(SocialAccount)
        .filter(
            SocialAccount.workspace_id == workspace_id,
            SocialAccount.platform == platform,
            SocialAccount.external_account_id == external_id,
        )
        .first()
    )
    if not acct:
        acct = SocialAccount(
            workspace_id=workspace_id,
            platform=platform,
            external_account_id=external_id,
        )
        db.add(acct)
        db.flush()

    acct.username = username
    acct.display_name = display_name
    acct.avatar_url = avatar_url
    acct.account_type = account_type
    acct.connection_status = "connected"
    acct.eligibility_status = eligibility
    acct.audit_status = audit_status
    acct.capabilities_json = capabilities
    if quota_info is not None:
        acct.quota_info_json = quota_info
    acct.is_active = True

    tok = db.query(OAuthToken).filter(OAuthToken.social_account_id == acct.id).first()
    if not tok:
        tok = OAuthToken(social_account_id=acct.id, access_token_enc=encrypt_secret(access_token) or "")
        db.add(tok)
    else:
        tok.access_token_enc = encrypt_secret(access_token) or tok.access_token_enc
    if refresh_token:
        tok.refresh_token_enc = encrypt_secret(refresh_token)
    tok.scopes = scopes
    tok.expires_at = expires_at
    tok.refresh_expires_at = refresh_expires_at
    tok.last_refreshed_at = datetime.now(timezone.utc)
    return acct


def _serialize_account(acct: SocialAccount) -> dict:
    tok = acct.oauth_token
    now = datetime.now(timezone.utc)
    token_status = "missing"
    expires_at_iso = None
    if tok:
        exp = tok.expires_at
        if exp and exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        expires_at_iso = exp.isoformat() if exp else None
        if exp and exp <= now:
            token_status = "expired"
        else:
            token_status = "valid"
    return {
        "id": acct.id,
        "workspace_id": acct.workspace_id,
        "platform": acct.platform,
        "external_account_id": acct.external_account_id,
        "username": acct.username,
        "display_name": acct.display_name,
        "avatar_url": acct.avatar_url,
        "account_type": acct.account_type,
        "connection_status": acct.connection_status,
        "eligibility_status": acct.eligibility_status,
        "audit_status": acct.audit_status,
        "capabilities": acct.capabilities_json,
        "quota_info": acct.quota_info_json,
        "is_active": acct.is_active,
        "token_status": token_status,
        "has_refresh_token": bool(tok and tok.refresh_token_enc),
        "token_expires_at": expires_at_iso,
        "scopes": tok.scopes if tok else "",
    }


@router.get("/accounts")
def list_accounts(
    workspace_id: Optional[int] = Query(default=None),
    platform: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    q = db.query(SocialAccount)
    if workspace_id:
        q = q.filter(SocialAccount.workspace_id == workspace_id)
    if platform:
        q = q.filter(SocialAccount.platform == platform)
    return {"accounts": [_serialize_account(a) for a in q.order_by(SocialAccount.platform.asc(), SocialAccount.id.asc()).all()]}


@router.post("/accounts/{account_id}/toggle")
def toggle_account(account_id: int, db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    acct = db.query(SocialAccount).filter(SocialAccount.id == account_id).first()
    if not acct:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan.")
    acct.is_active = not acct.is_active
    db.commit()
    return {"account": _serialize_account(acct)}


@router.post("/accounts/{account_id}/refresh-token")
def refresh_account_token(
    account_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    acct = db.query(SocialAccount).filter(SocialAccount.id == account_id).first()
    if not acct or not acct.oauth_token:
        raise HTTPException(status_code=404, detail="Akun atau token tidak ditemukan.")
    refresh_tok = decrypt_secret(acct.oauth_token.refresh_token_enc)
    if not refresh_tok:
        raise HTTPException(status_code=400, detail="Platform/akun ini tidak memiliki refresh token. Silakan lakukan Reconnect OAuth.")

    provider_key = "meta" if acct.platform in ("instagram", "facebook") else acct.platform
    cfg, secret = _get_provider_cfg(db, provider_key)
    if acct.platform == "youtube":
        refreshed = yt_client.refresh_access_token(cfg.client_id, secret, refresh_tok)
    elif acct.platform == "tiktok":
        refreshed = tt_client.refresh_tiktok_token(cfg.client_id, secret, refresh_tok)
    else:
        raise HTTPException(status_code=400, detail="Refresh otomatis hanya didukung YouTube dan TikTok.")

    acct.oauth_token.access_token_enc = encrypt_secret(refreshed["access_token"]) or acct.oauth_token.access_token_enc
    if refreshed.get("refresh_token"):
        acct.oauth_token.refresh_token_enc = encrypt_secret(refreshed["refresh_token"])
    acct.oauth_token.expires_at = refreshed.get("expires_at")
    acct.oauth_token.last_refreshed_at = datetime.now(timezone.utc)
    acct.connection_status = "connected"
    db.commit()

    log_audit(db, action="account.token_refreshed", user_id=user.id, workspace_id=acct.workspace_id, entity_type="social_account", entity_id=acct.id, ip_address=request.client.host if request.client else "local")
    return {"message": "Access token berhasil diperbarui.", "account": _serialize_account(acct)}


@router.delete("/accounts/{account_id}")
def disconnect_account(
    account_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    acct = db.query(SocialAccount).filter(SocialAccount.id == account_id).first()
    if not acct:
        raise HTTPException(status_code=404, detail="Akun tidak ditemukan.")
    ws_id = acct.workspace_id
    name = acct.display_name
    db.delete(acct)
    db.commit()
    log_audit(db, action="account.disconnect", user_id=user.id, workspace_id=ws_id, entity_type="social_account", entity_id=account_id, ip_address=request.client.host if request.client else "local", details={"display_name": name})
    return {"message": f"Akun '{name}' berhasil diputuskan."}


@router.get("/accounts/{account_id}/playlists")
def get_youtube_playlists(account_id: int, db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    acct = db.query(SocialAccount).filter(SocialAccount.id == account_id, SocialAccount.platform == "youtube").first()
    if not acct or not acct.oauth_token:
        raise HTTPException(status_code=404, detail="Akun YouTube tidak ditemukan.")
    token = decrypt_secret(acct.oauth_token.access_token_enc)
    if not token:
        raise HTTPException(status_code=500, detail="Gagal mendekripsi token.")
    try:
        items = yt_client.list_playlists(token, channel_id=acct.external_account_id)
        return {"playlists": [{"id": p["id"], "title": p.get("snippet", {}).get("title", "")} for p in items]}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/accounts/{account_id}/tiktok-creator-info")
def get_tiktok_creator_info(account_id: int, db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    acct = db.query(SocialAccount).filter(SocialAccount.id == account_id, SocialAccount.platform == "tiktok").first()
    if not acct or not acct.oauth_token:
        raise HTTPException(status_code=404, detail="Akun TikTok tidak ditemukan.")
    token = decrypt_secret(acct.oauth_token.access_token_enc)
    if not token:
        raise HTTPException(status_code=500, detail="Gagal mendekripsi token.")
    try:
        info = tt_client.query_creator_info(token)
        return {"creator_info": info}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))
