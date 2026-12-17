"""Gemini AI Content Assistant API (Title, Description, Caption, Hashtags, SEO, Hook, CTA, Translation, Grammar, Summary)."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.integrations.gemini.client import generate_content_metadata
from app.models import ApiConfiguration, User, Workspace
from app.security.auth import get_current_user, log_audit
from app.security.crypto import decrypt_secret

router = APIRouter(prefix="/api/v1/ai", tags=["ai"])


class AiGenerateRequest(BaseModel):
    workspace_id: int
    task: str = Field(
        default="full_metadata",
        description="full_metadata | title | description | caption | hashtags | seo_keywords | hooks | cta | translation | grammar_correction | summary | platform_optimization",
    )
    platform: str = "all"
    filename: str = ""
    description: str = ""
    transcript: str = ""
    target_language: Optional[str] = None
    model: Optional[str] = None


@router.post("/generate")
def generate_ai_content(
    payload: AiGenerateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ws = db.query(Workspace).filter(Workspace.id == payload.workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace tidak ditemukan.")

    cfg = db.query(ApiConfiguration).filter(ApiConfiguration.provider == "gemini").first()
    api_key = decrypt_secret(cfg.client_secret_enc) if cfg and cfg.client_secret_enc else None
    if not api_key:
        raise HTTPException(
            status_code=400,
            detail="Gemini API Key belum dikonfigurasi. Silakan masukkan Gemini API Key di halaman API Configuration.",
        )

    model_name = payload.model or (cfg.model_name if cfg and cfg.model_name else "gemini-2.5-flash")
    context = {
        "brand": ws.name,
        "niche": ws.niche,
        "target_audience": ws.target_audience,
        "language": ws.language,
        "filename": payload.filename,
        "description": payload.description,
        "transcript": payload.transcript,
    }
    try:
        output = generate_content_metadata(
            api_key=api_key,
            model=model_name,
            task=payload.task,
            context=context,
            platform=payload.platform,
            target_language=payload.target_language or ws.language,
        )
        log_audit(db, action="ai.generate", user_id=user.id, workspace_id=ws.id, details={"task": payload.task, "model": model_name}, ip_address=request.client.host if request.client else "local")
        return output
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Gemini API error: {exc}")
