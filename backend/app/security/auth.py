"""Authentication, CSRF protection, rate limiting, and audit logging helpers."""
from __future__ import annotations

import hashlib
import secrets
import time
from collections import defaultdict
from typing import Optional

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import AuditLog, User
from app.security.crypto import sign_session_token, verify_session_token

# Simple in-memory sliding-window rate limiter (per IP + route prefix)
_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)


def check_rate_limit(key: str, max_requests: int = 60, window_seconds: int = 60) -> None:
    now = time.monotonic()
    bucket = _RATE_BUCKETS[key]
    cutoff = now - window_seconds
    _RATE_BUCKETS[key] = [ts for ts in bucket if ts > cutoff]
    if len(_RATE_BUCKETS[key]) >= max_requests:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Terlalu banyak permintaan. Silakan coba lagi beberapa saat.",
        )
    _RATE_BUCKETS[key].append(now)


def set_session_cookies(response: Response, user: User) -> str:
    settings = get_settings()
    token = sign_session_token(user.id, user.session_nonce)
    csrf_token = secrets.token_urlsafe(32)
    max_age = settings.SESSION_TTL_HOURS * 3600
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.is_production,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        samesite="lax",
        secure=settings.is_production,
        max_age=max_age,
        path="/",
    )
    return csrf_token


def clear_session_cookies(response: Response) -> None:
    settings = get_settings()
    response.delete_cookie(settings.SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(settings.CSRF_COOKIE_NAME, path="/")


def hash_api_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    settings = get_settings()

    # 1. Support Bearer API token (used by Chrome Extension or CLI integrations)
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        raw_token = auth_header[7:].strip()
        if raw_token:
            token_hash = hash_api_token(raw_token)
            user = db.query(User).filter(User.api_token_hash == token_hash, User.is_active == True).first()
            if user:
                return user
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API token.")

    # 2. Session Cookie Authentication
    cookie_val = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not cookie_val:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")

    verified = verify_session_token(cookie_val)
    if not verified:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session.")

    user_id, nonce = verified
    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if not user or not user.session_nonce or not secrets.compare_digest(user.session_nonce, nonce):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session revoked or expired.")

    # 3. CSRF verification on state-changing cookie requests
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        csrf_cookie = request.cookies.get(settings.CSRF_COOKIE_NAME)
        csrf_header = request.headers.get("X-CSRF-Token")
        if csrf_cookie and csrf_header and not secrets.compare_digest(csrf_cookie, csrf_header):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token mismatch.")

    return user


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> Optional[User]:
    try:
        return get_current_user(request, db)
    except HTTPException:
        return None


def log_audit(
    db: Session,
    action: str,
    user_id: Optional[int] = None,
    workspace_id: Optional[int] = None,
    entity_type: str = "",
    entity_id: Optional[int] = None,
    ip_address: str = "",
    details: Optional[dict] = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        workspace_id=workspace_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        ip_address=ip_address,
        details_json=details or {},
    )
    db.add(entry)
    db.commit()
    return entry
