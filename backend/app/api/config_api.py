"""API Configuration endpoints: save masked secrets, copy redirect URI, test connections, setup guides."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.integrations.gemini.client import test_gemini_connection
from app.models import ApiConfiguration, SocialAccount, User
from app.security.auth import get_current_user, log_audit
from app.security.crypto import decrypt_secret, encrypt_secret, mask_secret

router = APIRouter(prefix="/api/v1/api-config", tags=["api-config"])


class ApiConfigUpdate(BaseModel):
    client_id: Optional[str] = None
    client_secret: Optional[str] = None  # plaintext input, stored encrypted; never returned plaintext
    redirect_uri: Optional[str] = None
    scopes: Optional[str] = None
    app_review_status: Optional[str] = None
    audit_status: Optional[str] = None
    model_name: Optional[str] = None
    extra_config: Optional[dict] = None


def _serialize_cfg(db: Session, cfg: ApiConfiguration) -> dict:
    raw_secret = decrypt_secret(cfg.client_secret_enc) if cfg.client_secret_enc else None
    platforms = ["instagram", "facebook"] if cfg.provider == "meta" else [cfg.provider]
    connected_accounts = db.query(SocialAccount).filter(SocialAccount.platform.in_(platforms)).count()
    return {
        "provider": cfg.provider,
        "client_id": cfg.client_id,
        "has_secret": bool(raw_secret),
        "secret_masked": mask_secret(raw_secret) if raw_secret else "",
        "redirect_uri": cfg.redirect_uri,
        "scopes": cfg.scopes,
        "app_review_status": cfg.app_review_status,
        "audit_status": cfg.audit_status,
        "model_name": cfg.model_name,
        "extra_config": cfg.extra_config_json,
        "connected_accounts": connected_accounts,
        "last_tested_at": cfg.last_tested_at.isoformat() if cfg.last_tested_at else None,
        "last_test_status": cfg.last_test_status,
        "last_test_message": cfg.last_test_message,
    }


@router.get("")
def list_api_configs(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    items = db.query(ApiConfiguration).order_by(ApiConfiguration.id.asc()).all()
    return {"configurations": [_serialize_cfg(db, c) for c in items]}


@router.put("/{provider}")
def update_api_config(
    provider: str,
    payload: ApiConfigUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    cfg = db.query(ApiConfiguration).filter(ApiConfiguration.provider == provider).first()
    if not cfg:
        raise HTTPException(status_code=404, detail=f"Provider '{provider}' tidak ditemukan.")

    if payload.client_id is not None:
        cfg.client_id = payload.client_id.strip()
    if payload.client_secret is not None and payload.client_secret.strip() != "":
        cfg.client_secret_enc = encrypt_secret(payload.client_secret.strip())
    if payload.redirect_uri is not None:
        cfg.redirect_uri = payload.redirect_uri.strip()
    if payload.scopes is not None:
        cfg.scopes = payload.scopes.strip()
    if payload.app_review_status is not None:
        cfg.app_review_status = payload.app_review_status.strip()
    if payload.audit_status is not None:
        cfg.audit_status = payload.audit_status.strip()
    if payload.model_name is not None:
        cfg.model_name = payload.model_name.strip()
    if payload.extra_config is not None:
        cfg.extra_config_json = payload.extra_config

    db.commit()
    db.refresh(cfg)
    log_audit(db, action="api_config.update", user_id=user.id, entity_type="api_configuration", entity_id=cfg.id, details={"provider": provider}, ip_address=request.client.host if request.client else "local")
    return {"configuration": _serialize_cfg(db, cfg), "message": f"Konfigurasi {provider.upper()} disimpan secara terenkripsi."}


@router.post("/{provider}/test")
def test_api_config(
    provider: str,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    cfg = db.query(ApiConfiguration).filter(ApiConfiguration.provider == provider).first()
    if not cfg:
        raise HTTPException(status_code=404, detail=f"Provider '{provider}' tidak ditemukan.")

    secret = decrypt_secret(cfg.client_secret_enc) if cfg.client_secret_enc else ""
    now = datetime.now(timezone.utc)

    if provider == "gemini":
        ok, msg = test_gemini_connection(secret, cfg.model_name or "gemini-2.5-flash")
    else:
        if not cfg.client_id or not secret or not cfg.redirect_uri:
            ok = False
            msg = f"Client ID/Key, Client Secret, dan Redirect URI untuk {provider.upper()} harus diisi lengkap."
        else:
            ok = True
            msg = (
                f"Kredensial OAuth {provider.upper()} lengkap dan terenkripsi. "
                f"Klik 'Connect' pada halaman Social Accounts untuk menguji otorisasi OAuth 2.0 langsung dengan server {provider.title()}."
            )

    cfg.last_tested_at = now
    cfg.last_test_status = "ok" if ok else "failed"
    cfg.last_test_message = msg
    db.commit()
    log_audit(db, action="api_config.test", user_id=user.id, details={"provider": provider, "ok": ok}, ip_address=request.client.host if request.client else "local")
    return {"ok": ok, "message": msg, "configuration": _serialize_cfg(db, cfg)}
