"""Official Google Gemini API client using google-genai SDK with strict factual guardrails."""
from __future__ import annotations

import json
from typing import Any, Optional

from google import genai
from google.genai import types

SYSTEM_GUARDRAIL = (
    "You are SocialPilot Studio's AI Content Assistant. "
    "STRICT RULES:\n"
    "1. Base your output ONLY on the provided filename, user description, transcript, workspace niche, language, and target audience.\n"
    "2. NEVER invent factual claims, statistics, citations, or events that are not supported by the provided video context.\n"
    "3. NEVER promise or guarantee that a video will go viral or achieve guaranteed view counts.\n"
    "4. Respect the requested language (Indonesian or English) naturally and clearly.\n"
    "5. Always return valid JSON matching the requested schema when asked for structured output."
)


def test_gemini_connection(api_key: str, model: str = "gemini-2.5-flash") -> tuple[bool, str]:
    if not api_key:
        return False, "Gemini API Key belum dikonfigurasi."
    try:
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model=model,
            contents="Reply with OK only.",
            config=types.GenerateContentConfig(max_output_tokens=10, temperature=0.0),
        )
        text = (resp.text or "").strip()
        return True, f"Koneksi Gemini berhasil ({model}). Respons: {text[:40]}"
    except Exception as exc:
        return False, f"Gagal terhubung ke Gemini API: {exc}"


def generate_content_metadata(
    api_key: str,
    model: str,
    task: str,
    context: dict[str, Any],
    platform: str = "all",
    target_language: Optional[str] = None,
) -> dict[str, Any]:
    """Generate editable metadata using real Gemini API."""
    if not api_key:
        raise RuntimeError("Gemini API Key belum dikonfigurasi. Silakan masukkan API Key di halaman API Configuration.")

    lang = target_language or context.get("language") or "Indonesian"
    prompt = f"""
Task: {task}
Target Platform: {platform}
Output Language: {lang}
Workspace Brand: {context.get("brand", "")}
Workspace Niche: {context.get("niche", "")}
Target Audience: {context.get("target_audience", "")}
Filename: {context.get("filename", "")}
User Description: {context.get("description", "")}
Transcript (if any): {context.get("transcript", "")}

Return a JSON object with these keys (fill only relevant fields cleanly, keep others as empty string or empty list):
{{
  "title": "concise engaging title without clickbait fabrications",
  "description": "clear platform-ready description",
  "caption": "social media caption",
  "hashtags": ["#tag1", "#tag2"],
  "seo_keywords": ["keyword1", "keyword2"],
  "hooks": ["hook option 1", "hook option 2"],
  "cta": "natural call to action",
  "summary": "concise content summary",
  "translated_text": "translated output if task is translation",
  "corrected_text": "grammar corrected output if task is grammar_correction",
  "platform_notes": "brief optimization tip for the selected platform"
}}
"""
    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model or "gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_GUARDRAIL,
            temperature=0.5,
            response_mime_type="application/json",
        ),
    )
    raw_text = (response.text or "{}").strip()
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        parsed = {"description": raw_text}

    usage = {}
    if getattr(response, "usage_metadata", None):
        um = response.usage_metadata
        usage = {
            "prompt_tokens": getattr(um, "prompt_token_count", None),
            "output_tokens": getattr(um, "candidates_token_count", None),
            "total_tokens": getattr(um, "total_token_count", None),
        }

    return {"result": parsed, "model": model, "usage": usage}
