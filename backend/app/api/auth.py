"""Authentication API endpoints: initial setup/register, login, logout, session, extension API token."""
from __future__ import annotations

import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security.auth import (
    check_rate_limit,
    clear_session_cookies,
    get_current_user,
    hash_api_token,
    log_audit,
    set_session_cookies,
)
from app.security.crypto import hash_password, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    username: str = Field(min_length=3, max_length=60)
    full_name: str = Field(default="", max_length=120)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        val = v.strip().lower()
        if "@" not in val or "." not in val.split("@", 1)[-1]:
            raise ValueError("Format email tidak valid.")
        return val


class LoginRequest(BaseModel):
    email_or_username: str = Field(min_length=1)
    password: str = Field(min_length=1)


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "username": user.username,
        "full_name": user.full_name,
        "role": user.role,
        "has_api_token": bool(user.api_token_hash),
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.get("/status")
def auth_status(db: Session = Depends(get_db)):
    user_count = db.query(User).count()
    return {"initialized": user_count > 0, "user_count": user_count}


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "local"
    check_rate_limit(f"auth_register:{ip}", max_requests=10, window_seconds=60)

    if db.query(User).filter((User.email == payload.email.lower()) | (User.username == payload.username.strip())).first():
        raise HTTPException(status_code=400, detail="Email atau username sudah terdaftar.")

    is_first = db.query(User).count() == 0
    nonce = secrets.token_urlsafe(24)
    user = User(
        email=payload.email.lower(),
        username=payload.username.strip(),
        full_name=payload.full_name.strip() or payload.username.strip(),
        password_hash=hash_password(payload.password),
        role="admin" if is_first else "editor",
        session_nonce=nonce,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    csrf = set_session_cookies(response, user)
    log_audit(db, action="auth.register", user_id=user.id, entity_type="user", entity_id=user.id, ip_address=ip)
    return {"user": _serialize_user(user), "csrf_token": csrf}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "local"
    check_rate_limit(f"auth_login:{ip}", max_requests=20, window_seconds=60)

    ident = payload.email_or_username.strip().lower()
    user = db.query(User).filter((User.email == ident) | (User.username == payload.email_or_username.strip())).first()
    if not user or not verify_password(payload.password, user.password_hash):
        log_audit(db, action="auth.login_failed", ip_address=ip, details={"identifier": ident})
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Email/username atau password salah.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Akun tidak aktif.")

    user.session_nonce = secrets.token_urlsafe(24)
    user.last_login_at = datetime.now(timezone.utc)
    db.commit()

    csrf = set_session_cookies(response, user)
    log_audit(db, action="auth.login", user_id=user.id, entity_type="user", entity_id=user.id, ip_address=ip)
    return {"user": _serialize_user(user), "csrf_token": csrf}


@router.post("/logout")
def logout(request: Request, response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.session_nonce = ""
    db.commit()
    clear_session_cookies(response)
    ip = request.client.host if request.client else "local"
    log_audit(db, action="auth.logout", user_id=user.id, entity_type="user", entity_id=user.id, ip_address=ip)
    return {"message": "Logout berhasil."}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"user": _serialize_user(user)}


@router.post("/extension-token")
def generate_extension_token(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Generate a revocable Bearer token for the Chrome Extension companion."""
    raw_token = f"sps_{secrets.token_urlsafe(36)}"
    user.api_token_hash = hash_api_token(raw_token)
    db.commit()
    ip = request.client.host if request.client else "local"
    log_audit(db, action="auth.extension_token_generated", user_id=user.id, entity_type="user", entity_id=user.id, ip_address=ip)
    return {
        "api_token": raw_token,
        "notice": "Simpan token ini sekarang. Token tidak akan ditampilkan lagi setelah jendela ini ditutup.",
    }


@router.delete("/extension-token")
def revoke_extension_token(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.api_token_hash = None
    db.commit()
    ip = request.client.host if request.client else "local"
    log_audit(db, action="auth.extension_token_revoked", user_id=user.id, entity_type="user", entity_id=user.id, ip_address=ip)
    return {"message": "Token ekstensi berhasil dicabut."}
