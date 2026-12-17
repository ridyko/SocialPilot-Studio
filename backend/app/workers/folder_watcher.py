"""Automatic Video Folder Monitoring (Watchdog) for AUTO-PUBLISHER workspaces."""
from __future__ import annotations

import logging
import shutil
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from app.config import get_settings
from app.database import SessionLocal
from app.integrations.gemini.client import generate_content_metadata
from app.models import ApiConfiguration, AutomationRule, MediaFile, Post, PostPlatform, SocialAccount, UploadJob, Workspace
from app.security.crypto import decrypt_secret
from app.services.notifications import create_notification
from app.utils.video import compute_sha256, generate_thumbnail, probe_media, validate_media

logger = logging.getLogger("socialpilot.watcher")

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}


def _wait_for_file_stable(path: Path, checks: int = 3, interval: float = 0.8) -> bool:
    """Ensure file copy has completed before processing."""
    prev_size = -1
    stable_count = 0
    for _ in range(30):
        if not path.exists():
            return False
        curr_size = path.stat().st_size
        if curr_size > 0 and curr_size == prev_size:
            stable_count += 1
            if stable_count >= checks:
                return True
        else:
            stable_count = 0
            prev_size = curr_size
        time.sleep(interval)
    return path.exists() and path.stat().st_size > 0


def ingest_incoming_file(workspace_id: int, incoming_path: Path) -> Optional[dict]:
    """Process a single incoming video file safely without deleting the original."""
    if not incoming_path.exists() or incoming_path.suffix.lower() not in VIDEO_EXTENSIONS:
        return None
    if not _wait_for_file_stable(incoming_path):
        return None

    db = SessionLocal()
    settings = get_settings()
    try:
        ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
        rule = db.query(AutomationRule).filter(AutomationRule.workspace_id == workspace_id).first()
        if not ws or not rule:
            return None

        base_dir = Path(rule.watch_folder_path)
        proc_dir = base_dir / "PROCESSING"
        ready_dir = base_dir / "READY"
        failed_dir = base_dir / "FAILED"
        for d in (proc_dir, ready_dir, failed_dir):
            d.mkdir(parents=True, exist_ok=True)

        # Move INCOMING -> PROCESSING
        proc_path = proc_dir / incoming_path.name
        if proc_path.exists():
            proc_path = proc_dir / f"{incoming_path.stem}_{int(time.time())}{incoming_path.suffix}"
        shutil.move(str(incoming_path), str(proc_path))

        sha = compute_sha256(proc_path)
        dup = db.query(MediaFile).filter(MediaFile.workspace_id == ws.id, MediaFile.sha256_hash == sha).first()
        if dup:
            # Move back to READY with duplicate note; never delete!
            dest = ready_dir / proc_path.name
            shutil.move(str(proc_path), str(dest))
            create_notification(
                db,
                notification_type="duplicate_detected",
                severity="warning",
                title="Duplikasi video terdeteksi (Folder Watcher)",
                message=f"File '{incoming_path.name}' memiliki hash SHA-256 yang sama dengan media #{dup.id}. Dilewati untuk mencegah upload ganda.",
                workspace_id=ws.id,
            )
            return {"status": "duplicate", "existing_media_id": dup.id}

        meta = probe_media(proc_path)
        val_status, val_notes = validate_media(meta, proc_path.name)
        if val_status == "invalid":
            fail_dest = failed_dir / proc_path.name
            shutil.move(str(proc_path), str(fail_dest))
            create_notification(
                db,
                notification_type="video_invalid",
                severity="error",
                title="Video tidak valid (Folder Watcher)",
                message=f"File '{incoming_path.name}' gagal validasi FFprobe dan dipindahkan ke FAILED.",
                workspace_id=ws.id,
            )
            return {"status": "invalid"}

        # Copy to managed media library & move original to READY (original preserved!)
        stored_name = f"{uuid.uuid4().hex}_{proc_path.name}"
        managed_path = settings.media_dir / stored_name
        shutil.copy2(str(proc_path), str(managed_path))

        ready_path = ready_dir / proc_path.name
        shutil.move(str(proc_path), str(ready_path))

        thumb_name = f"{uuid.uuid4().hex}.jpg"
        thumb_path = settings.thumbnails_dir / thumb_name
        has_thumb = generate_thumbnail(managed_path, thumb_path, timestamp_sec=1.0)

        media = MediaFile(
            workspace_id=ws.id,
            original_filename=incoming_path.name,
            stored_filename=stored_name,
            file_path=str(managed_path),
            thumbnail_path=str(thumb_path) if has_thumb else None,
            sha256_hash=sha,
            mime_type="video/mp4",
            media_kind="video",
            file_size_bytes=meta.get("file_size_bytes", 0),
            duration_sec=meta.get("duration_sec"),
            width=meta.get("width"),
            height=meta.get("height"),
            aspect_ratio=meta.get("aspect_ratio", "unknown"),
            video_codec=meta.get("video_codec", ""),
            audio_codec=meta.get("audio_codec", ""),
            fps=meta.get("fps"),
            validation_status=val_status,
            validation_notes_json=val_notes,
            source_type="folder_watcher",
            source_folder_path=str(ready_path),
        )
        db.add(media)
        db.flush()

        # Optional Gemini AI metadata generation
        title = incoming_path.stem.replace("_", " ").replace("-", " ").strip()
        description = ""
        hashtags = ws.default_hashtags
        if rule.auto_ai_metadata:
            gem_cfg = db.query(ApiConfiguration).filter(ApiConfiguration.provider == "gemini").first()
            api_key = decrypt_secret(gem_cfg.client_secret_enc) if gem_cfg and gem_cfg.client_secret_enc else None
            if api_key:
                try:
                    ai_out = generate_content_metadata(
                        api_key=api_key,
                        model=(gem_cfg.model_name if gem_cfg else "") or "gemini-2.5-flash",
                        task="full_metadata",
                        context={
                            "brand": ws.name,
                            "niche": ws.niche,
                            "target_audience": ws.target_audience,
                            "language": ws.language,
                            "filename": incoming_path.name,
                            "description": f"Auto-detected video from {ws.name} watch folder.",
                        },
                    )
                    res = ai_out.get("result", {})
                    title = res.get("title") or title
                    description = res.get("description") or ""
                    if res.get("hashtags"):
                        hashtags = " ".join(res["hashtags"])
                except Exception as exc:
                    logger.warning("Gemini AI auto-metadata skipped: %s", exc)

        initial_status = "Awaiting Approval" if rule.require_approval else "Queued"
        post = Post(
            workspace_id=ws.id,
            media_file_id=media.id,
            title=title,
            description=description,
            status=initial_status,
            requires_approval=rule.require_approval,
        )
        db.add(post)
        db.flush()

        platforms = rule.default_platforms_json or ["youtube"]
        for plat in platforms:
            acct = (
                db.query(SocialAccount)
                .filter(SocialAccount.workspace_id == ws.id, SocialAccount.platform == plat, SocialAccount.is_active == True)
                .first()
            )
            idem = f"fw-{ws.id}-{media.id}-{plat}-{uuid.uuid4().hex[:8]}"
            pp = PostPlatform(
                post_id=post.id,
                social_account_id=acct.id if acct else None,
                platform=plat,
                content_format="short" if media.aspect_ratio == "9:16" else "video",
                title=title,
                description=description,
                caption=description or title,
                hashtags=hashtags,
                privacy_status="private",
                timezone=ws.timezone,
                status=initial_status,
                idempotency_key=idem,
                user_consent_confirmed=not rule.require_approval,
            )
            db.add(pp)
            db.flush()

            job = UploadJob(
                workspace_id=ws.id,
                post_platform_id=pp.id,
                status=initial_status,
                idempotency_key=f"job-{idem}",
            )
            db.add(job)

        rule.last_scan_at = datetime.now(timezone.utc)
        db.commit()

        create_notification(
            db,
            notification_type="approval_required" if rule.require_approval else "watcher_ingested",
            severity="info",
            title=f"Video baru terdeteksi di {ws.name}",
            message=f"'{incoming_path.name}' berhasil divalidasi dan masuk status '{initial_status}'.",
            workspace_id=ws.id,
            related_entity_type="post",
            related_entity_id=post.id,
        )
        return {"status": "ingested", "media_id": media.id, "post_id": post.id}
    finally:
        db.close()


class _WorkspaceIncomingHandler(FileSystemEventHandler):
    def __init__(self, workspace_id: int) -> None:
        self.workspace_id = workspace_id

    def on_created(self, event) -> None:
        if event.is_directory:
            return
        path = Path(event.src_path)
        if path.suffix.lower() in VIDEO_EXTENSIONS:
            threading.Thread(target=ingest_incoming_file, args=(self.workspace_id, path), daemon=True).start()


class FolderWatcherManager:
    def __init__(self) -> None:
        self._observer: Optional[Observer] = None
        self._watches: dict[int, object] = {}

    def start(self) -> None:
        if self._observer and self._observer.is_alive():
            return
        self._observer = Observer()
        self._observer.start()
        self.sync_rules()
        logger.info("FolderWatcherManager started.")

    def stop(self) -> None:
        if self._observer:
            self._observer.stop()
            self._observer.join(timeout=5.0)
            self._observer = None
            self._watches.clear()

    def sync_rules(self) -> None:
        if not self._observer:
            return
        db = SessionLocal()
        try:
            rules = db.query(AutomationRule).all()
            for rule in rules:
                existing = self._watches.get(rule.workspace_id)
                if rule.watch_enabled and rule.watch_folder_path:
                    incoming = Path(rule.watch_folder_path) / "INCOMING"
                    incoming.mkdir(parents=True, exist_ok=True)
                    if not existing:
                        watch = self._observer.schedule(
                            _WorkspaceIncomingHandler(rule.workspace_id),
                            str(incoming),
                            recursive=False,
                        )
                        self._watches[rule.workspace_id] = watch
                elif existing:
                    try:
                        self._observer.unschedule(existing)
                    except Exception:
                        pass
                    self._watches.pop(rule.workspace_id, None)
        finally:
            db.close()

    def scan_workspace_now(self, workspace_id: int) -> list[dict]:
        db = SessionLocal()
        try:
            rule = db.query(AutomationRule).filter(AutomationRule.workspace_id == workspace_id).first()
            if not rule or not rule.watch_folder_path:
                return []
            incoming = Path(rule.watch_folder_path) / "INCOMING"
            incoming.mkdir(parents=True, exist_ok=True)
            results = []
            for p in sorted(incoming.iterdir()):
                if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS:
                    res = ingest_incoming_file(workspace_id, p)
                    if res:
                        results.append({"file": p.name, **res})
            return results
        finally:
            db.close()


folder_watcher = FolderWatcherManager()
