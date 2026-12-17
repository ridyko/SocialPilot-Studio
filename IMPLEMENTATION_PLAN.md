# IMPLEMENTATION_PLAN.md — SocialPilot Studio

## 1. Ringkasan Arsitektur

**SocialPilot Studio** adalah aplikasi web *Social Media Management & Automatic Content Publisher* modular yang terdiri dari:

- **Backend (`backend/`)**: Python 3.13 + FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic v2 + APScheduler (persisten via SQLAlchemyJobStore / database-backed scheduler) + Watchdog (Folder Watcher) + FFmpeg/FFprobe + `httpx` untuk integrasi API resmi + `google-genai` untuk Gemini AI + enkripsi Fernet/AES-GCM untuk penyimpanan token dan secret.
- **Frontend (`frontend/`)**: React + TypeScript + Vite + Tailwind CSS + komponen UI bergaya Shadcn UI (Radix-ready / accessible) + Lucide Icons + Recharts + dukungan Dark/Light mode, responsive desktop & mobile, 16 menu sidebar lengkap.
- **Database**: SQLite (default lokal, zero-config, dengan WAL mode & foreign keys enabled) dan dukungan penuh PostgreSQL untuk production via `DATABASE_URL`.
- **Storage (`storage/`)**:
  - `storage/media/` — file media terunggah & thumbnail hasil FFprobe/FFmpeg.
  - `storage/AUTO-PUBLISHER/BIRUNATIKA/{INCOMING,PROCESSING,READY,PUBLISHED,FAILED}`
  - `storage/AUTO-PUBLISHER/BLOXDAYO/{INCOMING,PROCESSING,READY,PUBLISHED,FAILED}`
  - `storage/backups/` — backup database otomatis/manual.
- **Chrome Extension (`browser-extension/`)**: Manifest V3 pendamping untuk quick-access dashboard, upload queue, scheduled posts, dan upload file ke backend secara aman.
- **Deployment (`docker-compose.yml`, `scripts/`, `docs/`)**: Docker & Docker Compose, skrip instalasi & start untuk macOS, Linux, dan Windows.

---

## 2. Desain Database (17 Tabel Inti)

Semua tabel menggunakan primary key, foreign keys dengan `ON DELETE CASCADE`/`SET NULL`, index yang sesuai, dan kolom `created_at` / `updated_at` (UTC):

1. `users` — akun pengguna lokal (email, username, password_hash PBKDF2/bcrypt, role, is_active).
2. `workspaces` — workspace brand (default seed: **BIRUNATIKA** & **Bloxdayo Studio**), niche, target_audience, language, timezone, default_hashtags, default_schedule_json, folder_slug.
3. `social_accounts` — akun terhubung per workspace & platform (`youtube`, `instagram`, `tiktok`, `facebook`), external_account_id, username, display_name, account_type, eligibility_status, audit_status, quota_info_json, is_active.
4. `oauth_tokens` — token terenkripsi (`access_token_enc`, `refresh_token_enc`), `token_type`, `scopes`, `expires_at`, `refresh_expires_at`, `last_refreshed_at`.
5. `media_files` — file video/foto di Media Library: `sha256_hash` (deteksi duplikat), `original_filename`, `file_path`, `thumbnail_path`, `mime_type`, `file_size_bytes`, `duration_sec`, `width`, `height`, `aspect_ratio`, `video_codec`, `audio_codec`, `fps`, `validation_status`, `validation_notes_json`, `source_type` (`manual` | `folder_watcher`).
6. `posts` — entitas konten universal lintas platform (workspace_id, media_file_id, title, description, status, requires_approval, approved_by, approved_at).
7. `post_platforms` — konfigurasi spesifik per platform & akun (target title, description, caption, hashtags, privacy_status, made_for_kids, category_id, playlist_id, allow_comments, allow_duet, allow_stitch, commercial_content_json, custom_thumbnail_path, scheduled_at, platform_status, idempotency_key).
8. `schedules` — aturan penjadwalan berulang/kustom per workspace/platform (daily/weekly/monthly/custom, timezone IANA, is_paused, next_run_at).
9. `upload_jobs` — antrean pekerjaan persisten dengan status lengkap (`Draft`, `Awaiting Approval`, `Scheduled`, `Queued`, `Validating`, `Processing`, `Uploading`, `Awaiting Platform Processing`, `Awaiting Manual Publishing`, `Published`, `Failed`, `Cancelled`), progress_pct, retry_count, max_retries, next_retry_at, external_upload_session_id, idempotency_key, error_code, error_message.
10. `upload_attempts` — catatan tiap percobaan upload (attempt_number, started_at, finished_at, http_status, response_summary, error_detail).
11. `publish_results` — hasil publikasi resmi dari platform (external_post_id, external_url, actual_privacy_status, platform_container_id, raw_metadata_json, published_at).
12. `analytics_snapshots` — snapshot metrik asli dari API resmi (views, likes, comments, shares, subscribers_or_followers, engagement_rate, data_availability_status, unavailability_reason, period_start, period_end).
13. `automation_rules` — konfigurasi Folder Watcher & otomatisasi per workspace (watch_enabled, watch_folder_path, auto_ai_metadata, require_approval, auto_schedule, default_platforms_json).
14. `notifications` — pusat notifikasi dalam aplikasi (type, severity, title, message, is_read, related_entity_type, related_entity_id).
15. `api_configurations` — konfigurasi kredensial OAuth & AI per provider (`youtube`, `meta`, `tiktok`, `gemini`), client_id, client_secret_enc, redirect_uri, scopes, app_review_status, audit_status, extra_config_json, last_tested_at, last_test_status.
16. `audit_logs` — log aktivitas & keamanan (user_id, workspace_id, action, entity_type, entity_id, ip_address, details_json).
17. `application_settings` — pengaturan global aplikasi (theme, public_media_base_url, telegram_bot_token_enc, telegram_chat_id, smtp_config_enc, local_scheduler_notice_dismissed, max_concurrent_uploads).

---

## 3. Strategi Keamanan

- **Enkripsi Secret & Token**: `cryptography.fernet.Fernet` dengan key dari `APP_ENCRYPTION_KEY` di `.env` (otomatis dibuat pada instalasi lokal jika belum ada, tidak pernah di-commit ke Git).
- **Autentikasi & Sesi**: Session cookie `HttpOnly`, `SameSite=Lax` (atau `Secure` di HTTPS), plus dukungan token Bearer untuk Chrome Extension; proteksi CSRF token untuk permintaan mutasi berbasis cookie.
- **OAuth 2.0**: State parameter acak tersimpan dengan TTL + PKCE (`S256`) untuk YouTube dan TikTok.
- **Masking Data Sensitif**: Client secret, API key, dan access token tidak pernah dikirim utuh ke frontend (hanya status `configured: true` dan 4 karakter terakhir yang dimasking).
- **Rate Limiting & Validasi**: Validasi MIME/magic-bytes & FFprobe pada file upload, pembatasan ukuran file, ORM parameterized queries (proteksi SQLi), sanitasi output (proteksi XSS).

---

## 4. Strategi Integrasi Platform Resmi

- **YouTube Data API v3 + YouTube Analytics API**:
  - Resumable upload 2-tahap (`videos.insert` + `thumbnails.set` + `playlistItems.insert`).
  - Memverifikasi `status.privacyStatus` aktual dari respons YouTube (tidak pernah mengklaim *Public* jika dikunci *Private* oleh proyek yang belum diaudit).
- **Instagram Graph API (Meta)**:
  - Mendukung **Resumable Upload** (`upload_type=resumable` ke `rupload.facebook.com`) untuk Reels agar file lokal bisa diunggah langsung tanpa memerlukan URL publik.
  - Untuk tipe media yang memerlukan `video_url`/`image_url` publik, memvalidasi bahwa URL bukan `localhost`/`127.0.0.1` dan menggunakan Public Media Storage URL yang dikonfigurasi pengguna (mis. S3/R2/VPS HTTPS).
  - Polling status container (`IN_PROGRESS` -> `FINISHED`) sebelum `media_publish`, serta monitoring `content_publishing_limit`.
- **Facebook Graph API (Meta)**:
  - Page selection (`me/accounts`), Page Reels 3-tahap (`/{page_id}/video_reels`), dan Page Video (`/{page_id}/videos`), plus Page Insights.
- **TikTok Content Posting API v2**:
  - Wajib memanggil `/v2/post/publish/creator_info/query/` terlebih dahulu untuk opsi privasi & interaksi kreator.
  - Mendukung Direct Post (`/v2/post/publish/video/init/`) dan Inbox/Draft (`/v2/post/publish/inbox/video/init/`).
  - Jika aplikasi belum lolos audit TikTok, menampilkan status audit secara transparan, mematuhi pembatasan `SELF_ONLY`, atau menandai job sebagai `Awaiting Manual Publishing`.
- **Google Gemini API (`google-genai`)**:
  - Menghasilkan Title, Description, Caption, Hashtags, SEO Keywords, Hook, CTA, Translation, Grammar Correction, dan Summary dalam Bahasa Indonesia & Inggris berdasarkan metadata/konteks asli tanpa mengarang fakta atau menjanjikan viralitas.

---

## 5. Rencana Fase Pengembangan (Phase 1 – Phase 9)

- **Phase 1**: Inisialisasi proyek, struktur folder, database + migrasi Alembic, autentikasi, dashboard 16 menu, multi-workspace (seed BIRUNATIKA & Bloxdayo Studio).
- **Phase 2**: Media Library, validasi & thumbnail FFmpeg/FFprobe, Universal Post Composer (dengan halaman review & persetujuan), persistent Upload Queue.
- **Phase 3**: YouTube OAuth 2.0 + Resumable Upload + YouTube Analytics API.
- **Phase 4**: Meta OAuth 2.0 + Instagram Reels/Video/Photo + Facebook Page Reels/Video + Insights.
- **Phase 5**: TikTok OAuth 2.0 (PKCE) + Creator Info + Direct Post / Inbox Draft + Audit & Manual Publishing fallback.
- **Phase 6**: Persistent Scheduler (APScheduler + timezone DST) + Interactive Content Calendar (Monthly/Weekly/Daily + drag & drop).
- **Phase 7**: Gemini AI Content Assistant + Watchdog Folder Watcher (`AUTO-PUBLISHER`) + Automation Rules.
- **Phase 8**: Real Analytics Dashboard (dengan status `N/A` jujur jika belum ada izin/data) + Notification Center + Chrome Extension (Manifest V3).
- **Phase 9**: Security audit, automated tests (pytest + Vitest), Docker & Docker Compose, skrip instalasi lintas OS, dokumentasi lengkap Bahasa Indonesia.
