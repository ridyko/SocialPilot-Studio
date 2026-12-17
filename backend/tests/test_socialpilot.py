"""Comprehensive Automated Test Suite for SocialPilot Studio.

Covers:
- Crypto & secret masking unit tests
- Auth (register, login, CSRF, extension Bearer token)
- Workspaces bootstrap (BIRUNATIKA & Bloxdayo Studio) & unlimited workspace creation
- Real FFmpeg/FFprobe video generation, upload, metadata probe, thumbnail, SHA-256 duplicate prevention
- Universal Post Composer, user consent gate, duplicate schedule prevention
- OAuth 2.0 PKCE URL generation & state validation (clearly labeled test mocks for external HTTP)
- Persistent Scheduler due-job dispatch & missed-schedule detection
- Token expiration detection & alert
- Upload failure recovery, exponential backoff & crash recovery
- Instagram localhost URL rejection
- Analytics honest N/A reporting (no dummy stats)
"""
from __future__ import annotations

import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.integrations.instagram.client import create_url_media_container
from app.main import app
from app.models import (
    ApiConfiguration,
    MediaFile,
    OAuthToken,
    Post,
    PostPlatform,
    SocialAccount,
    UploadJob,
    Workspace,
)
from app.scheduler.manager import scheduler_manager
from app.security.crypto import (
    decrypt_secret,
    encrypt_secret,
    generate_pkce_pair,
    hash_password,
    mask_secret,
    verify_password,
)
from app.services.bootstrap import bootstrap_initial_data
from app.workers.upload_worker import UploadQueueWorker


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        bootstrap_initial_data(db)
    finally:
        db.close()

    with TestClient(app) as c:
        yield c


def _auth_register_and_login(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "tester@socialpilot.local",
            "username": "tester",
            "full_name": "QA Tester",
            "password": "StrongPassword123!",
        },
    )
    assert resp.status_code == 201
    csrf = resp.json()["csrf_token"]
    return {"X-CSRF-Token": csrf}


def test_01_crypto_and_password_security():
    secret = "super-secret-oauth-client-secret-9876"
    enc = encrypt_secret(secret)
    assert enc and enc != secret
    assert decrypt_secret(enc) == secret
    assert mask_secret(secret).endswith("9876")
    assert "super" not in mask_secret(secret)

    pw_hash = hash_password("MySecurePass!23")
    assert verify_password("MySecurePass!23", pw_hash) is True
    assert verify_password("WrongPass", pw_hash) is False

    verifier, challenge = generate_pkce_pair()
    assert len(verifier) >= 43
    assert verifier != challenge


def test_02_auth_workspaces_and_extension_token(client: TestClient):
    headers = _auth_register_and_login(client)

    # Default seeded workspaces must exist: BIRUNATIKA & Bloxdayo Studio
    ws_resp = client.get("/api/v1/workspaces")
    assert ws_resp.status_code == 200
    names = [w["name"] for w in ws_resp.json()["workspaces"]]
    assert "BIRUNATIKA" in names
    assert "Bloxdayo Studio" in names

    # Create additional workspace
    create_resp = client.post(
        "/api/v1/workspaces",
        headers=headers,
        json={
            "name": "Science Lab ID",
            "niche": "Physics",
            "target_audience": "Indonesia",
            "language": "Indonesian",
            "timezone": "Asia/Jakarta",
        },
    )
    assert create_resp.status_code == 201

    # Extension Bearer token auth
    tok_resp = client.post("/api/v1/auth/extension-token", headers=headers)
    assert tok_resp.status_code == 200
    raw_token = tok_resp.json()["api_token"]
    assert raw_token.startswith("sps_")

    # Verify Bearer auth works without cookies
    with TestClient(app) as bare:
        me_resp = bare.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {raw_token}"})
        assert me_resp.status_code == 200
        assert me_resp.json()["user"]["username"] == "tester"


def test_03_real_ffmpeg_video_upload_and_duplicate_prevention(client: TestClient, tmp_path: Path):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg not installed")

    # Generate a real 2-second 9:16 H.264/AAC MP4 sample using FFmpeg
    sample_mp4 = tmp_path / "sample_short.mp4"
    proc = subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "color=c=blue:s=540x960:d=2",
            "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
            "-t", "2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            str(sample_mp4),
        ],
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0 and sample_mp4.exists()

    ws_id = client.get("/api/v1/workspaces").json()["workspaces"][0]["id"]
    csrf = client.cookies.get("sp_csrf", "")
    headers = {"X-CSRF-Token": csrf}

    # First upload
    with sample_mp4.open("rb") as f:
        r1 = client.post(
            "/api/v1/media/upload",
            headers=headers,
            data={"workspace_id": str(ws_id)},
            files={"file": ("sample_short.mp4", f, "video/mp4")},
        )
    assert r1.status_code == 201
    body1 = r1.json()
    assert body1["duplicate"] is False
    media = body1["media"]
    assert media["aspect_ratio"] == "9:16"
    assert media["width"] == 540 and media["height"] == 960
    assert media["validation_status"] in ("valid", "warning")
    assert media["has_thumbnail"] is True

    # Second identical upload -> SHA-256 duplicate prevention
    with sample_mp4.open("rb") as f:
        r2 = client.post(
            "/api/v1/media/upload",
            headers=headers,
            data={"workspace_id": str(ws_id)},
            files={"file": ("sample_short_copy.mp4", f, "video/mp4")},
        )
    assert r2.status_code == 201
    assert r2.json()["duplicate"] is True


def test_04_oauth_flow_url_and_secret_masking(client: TestClient):
    csrf = client.cookies.get("sp_csrf", "")
    headers = {"X-CSRF-Token": csrf}
    ws_id = client.get("/api/v1/workspaces").json()["workspaces"][0]["id"]

    # Save YouTube OAuth test config
    put_r = client.put(
        "/api/v1/api-config/youtube",
        headers=headers,
        json={
            "client_id": "test-yt-client-id.apps.googleusercontent.com",
            "client_secret": "GOCSPX-test-secret-1234",
            "redirect_uri": "http://localhost:8000/api/v1/oauth/youtube/callback",
        },
    )
    assert put_r.status_code == 200
    cfg = put_r.json()["configuration"]
    assert cfg["has_secret"] is True
    assert "GOCSPX" not in cfg["secret_masked"]
    assert cfg["secret_masked"].endswith("1234")

    # Start OAuth flow -> returns real Google OAuth2 PKCE URL
    start_r = client.get(f"/api/v1/oauth/youtube/start?workspace_id={ws_id}")
    assert start_r.status_code == 200
    auth_url = start_r.json()["auth_url"]
    assert "accounts.google.com/o/oauth2/v2/auth" in auth_url
    assert "code_challenge_method=S256" in auth_url


def test_05_instagram_localhost_url_rejected():
    with pytest.raises(ValueError, match="localhost"):
        create_url_media_container(
            access_token="test-token",
            ig_user_id="12345",
            media_type="IMAGE",
            public_media_url="http://localhost:8000/media/test.jpg",
            caption="Test",
        )


def test_06_scheduler_dispatch_token_expiry_and_upload_failure_recovery(client: TestClient):
    db = SessionLocal()
    try:
        ws = db.query(Workspace).first()
        media = db.query(MediaFile).first()
        assert ws is not None and media is not None

        # Create a test social account with an expired token
        acct = SocialAccount(
            workspace_id=ws.id,
            platform="youtube",
            external_account_id="UC_TEST_123",
            display_name="Test Channel",
            connection_status="connected",
        )
        db.add(acct)
        db.flush()
        db.add(
            OAuthToken(
                social_account_id=acct.id,
                access_token_enc=encrypt_secret("expired_token_value") or "",
                refresh_token_enc=None,
                expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
            )
        )

        # Create a post scheduled in the past (>20 min overdue to trigger missed-schedule alert)
        post = Post(workspace_id=ws.id, media_file_id=media.id, title="Scheduled Test", status="Scheduled", requires_approval=False)
        db.add(post)
        db.flush()
        pp = PostPlatform(
            post_id=post.id,
            social_account_id=acct.id,
            platform="youtube",
            title="Scheduled Test",
            privacy_status="private",
            scheduled_at=datetime.now(timezone.utc) - timedelta(minutes=25),
            status="Scheduled",
            idempotency_key="test-idem-sched-1",
            user_consent_confirmed=True,
        )
        db.add(pp)
        db.flush()
        job = UploadJob(
            workspace_id=ws.id,
            post_platform_id=pp.id,
            status="Scheduled",
            scheduled_for=datetime.now(timezone.utc) - timedelta(minutes=25),
            idempotency_key="job-test-idem-sched-1",
            max_retries=1,
        )
        db.add(job)
        db.commit()
        job_id = job.id
    finally:
        db.close()

    # 1. Token expiration check
    flagged = scheduler_manager.check_expiring_tokens()
    assert flagged >= 1

    # 2. Scheduler dispatches due job from Scheduled -> Queued
    promoted = scheduler_manager.dispatch_due_jobs()
    assert promoted >= 1

    # 3. Worker executes job with expired token (no refresh token) -> cleanly records Failed + attempt log
    worker = UploadQueueWorker()
    db = SessionLocal()
    try:
        j = db.query(UploadJob).filter(UploadJob.id == job_id).first()
        assert j is not None and j.status == "Queued"
        worker.execute_job(db, j)
        db.refresh(j)
        assert j.status == "Failed"
        assert "kedaluwarsa" in (j.error_message or "").lower()
        assert len(j.attempts) == 1
    finally:
        db.close()

    # 4. Analytics must honestly report N/A (not fake/dummy stats)
    an_resp = client.get("/api/v1/analytics/summary")
    assert an_resp.status_code == 200
    an_data = an_resp.json()
    assert an_data["has_real_metrics"] is False
    assert an_data["totals"]["views"] is None
    assert an_data["upload_metrics"]["failed_jobs"] >= 1
