"""Notification center service (in-app + optional Telegram & SMTP)."""
from __future__ import annotations

import smtplib
from email.mime.text import MIMEText
from typing import Optional

import httpx
from sqlalchemy.orm import Session

from app.models import ApplicationSetting, Notification
from app.security.crypto import decrypt_secret


def _get_setting(db: Session, key: str) -> str:
    row = db.query(ApplicationSetting).filter(ApplicationSetting.key == key).first()
    if not row or not row.value:
        return ""
    if row.is_secret:
        return decrypt_secret(row.value) or ""
    return row.value


def create_notification(
    db: Session,
    notification_type: str,
    title: str,
    message: str,
    severity: str = "info",
    workspace_id: Optional[int] = None,
    related_entity_type: Optional[str] = None,
    related_entity_id: Optional[int] = None,
    dispatch_external: bool = True,
) -> Notification:
    notif = Notification(
        workspace_id=workspace_id,
        notification_type=notification_type,
        severity=severity,
        title=title,
        message=message,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)

    if dispatch_external:
        _try_send_telegram(db, f"[{severity.upper()}] {title}\n{message}")
        _try_send_email(db, f"[SocialPilot Studio] {title}", message)

    return notif


def _try_send_telegram(db: Session, text: str) -> tuple[bool, str]:
    token = _get_setting(db, "telegram_bot_token")
    chat_id = _get_setting(db, "telegram_chat_id")
    if not token or not chat_id:
        return False, "Telegram belum dikonfigurasi."
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": text},
            )
            if resp.status_code == 200:
                return True, "Pesan Telegram terkirim."
            return False, f"Telegram API HTTP {resp.status_code}: {resp.text[:200]}"
    except Exception as exc:
        return False, str(exc)


def _try_send_email(db: Session, subject: str, body: str) -> tuple[bool, str]:
    host = _get_setting(db, "smtp_host")
    port_str = _get_setting(db, "smtp_port") or "587"
    user = _get_setting(db, "smtp_user")
    password = _get_setting(db, "smtp_password")
    sender = _get_setting(db, "smtp_from") or user
    if not host or not user or not password:
        return False, "SMTP email belum dikonfigurasi."
    try:
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = sender
        with smtplib.SMTP(host, int(port_str), timeout=10) as server:
            server.starttls()
            server.login(user, password)
            server.send_message(msg)
        return True, "Email SMTP terkirim."
    except Exception as exc:
        return False, str(exc)
