# TASKS.md — SocialPilot Studio

Daftar tugas terstruktur per fase pengembangan.

## Phase 1: Foundation, Database, Auth, Dashboard & Workspaces
- [ ] Inisialisasi struktur direktori `socialpilot-studio/` lengkap
- [ ] Konfigurasi backend FastAPI (`requirements.txt`, `app/config.py`, `app/database.py`, `app/main.py`)
- [ ] Implementasi seluruh 17 model SQLAlchemy + Alembic migrations
- [ ] Implementasi security layer (Fernet encryption, password hashing, session cookies, CSRF, rate limiting, audit log)
- [ ] Seed otomatis workspace awal: **BIRUNATIKA** (`Asia/Jakarta`, ID) dan **Bloxdayo Studio** (`America/New_York`, EN)
- [ ] API Auth (register/setup awal, login, logout, session me, extension API token)
- [ ] API Workspaces CRUD + switch active workspace
- [ ] Inisialisasi frontend React + TypeScript + Vite + Tailwind CSS + Lucide + Recharts
- [ ] Layout SaaS premium (Dark/Light mode, 16 menu sidebar, responsive mobile drawer, notification bell, workspace switcher)
- [ ] Verifikasi backend & frontend berjalan lokal tanpa error

## Phase 2: Media Library, Universal Post Composer, FFmpeg & Upload Queue
- [ ] Modul FFprobe/FFmpeg (`utils/video.py`): validasi MP4/codec/audio, deteksi durasi/resolusi/rasio aspek (9:16, 16:9, 1:1), pembuatan thumbnail, kompresi/konversi opsional (hanya atas persetujuan)
- [ ] API Media Library (upload multipart + SHA-256 duplicate detection, list/filter/sort, preview stream, thumbnail, bulk delete, storage usage)
- [ ] API Posts & Universal Post Composer (multi-platform metadata, validasi kompatibilitas platform, review & approval)
- [ ] Persistent Upload Queue & Background Worker (12 status, idempotency key, exponential backoff, retry dengan pre-check duplikasi, cancel, crash recovery)
- [ ] UI Halaman: Media Library, Create Post (Universal Composer + Review Dialog), Upload Queue, Published Posts, Failed Posts

## Phase 3: YouTube Data API v3 & Analytics Integration
- [ ] OAuth 2.0 flow dengan state + PKCE (`youtube.upload`, `youtube.readonly`, `youtube.force-ssl`, `yt-analytics.readonly`)
- [ ] Channel listing, playlist listing, token refresh otomatis
- [ ] Resumable upload video (Shorts & long-form), custom thumbnail, scheduled `publishAt`, Made for Kids, privacy status verification
- [ ] YouTube Analytics API fetcher & quota tracker
- [ ] Pengujian alur OAuth & upload (unit/integration test + verifikasi endpoint API)

## Phase 4: Instagram & Facebook (Meta Graph API) Integration
- [ ] Meta OAuth 2.0 + long-lived token exchange + Page Access Token
- [ ] Instagram Business/Creator eligibility check, Resumable Upload Reels, URL-based upload validation (tolak localhost), container polling, publish, `content_publishing_limit`, IG Insights
- [ ] Facebook Page listing, Page Reels 3-step upload, Page Video upload, scheduled publishing, Page Insights
- [ ] Pengujian integrasi Meta

## Phase 5: TikTok Content Posting API v2 Integration
- [ ] TikTok OAuth 2.0 dengan PKCE + token refresh
- [ ] Creator Info Query (`/v2/post/publish/creator_info/query/`)
- [ ] Direct Post (`/v2/post/publish/video/init/`) & Inbox Draft (`/v2/post/publish/inbox/video/init/`)
- [ ] Status polling (`/v2/post/publish/status/fetch/`)
- [ ] Audit status UI, commercial content disclosure, kontrol privasi & interaksi kreator, fallback `Awaiting Manual Publishing`

## Phase 6: Persistent Scheduler & Content Calendar
- [ ] Persistent APScheduler dengan dukungan zona waktu (Asia/Jakarta, America/New_York, America/Los_Angeles, America/Chicago) + DST otomatis
- [ ] Daily/Weekly/Monthly/Custom & Bulk scheduling, pause/resume/cancel, duplicate schedule prevention
- [ ] Pemberitahuan jelas bila backend lokal mati
- [ ] UI Scheduled Posts & Content Calendar (Monthly/Weekly/Daily view, drag & drop reschedule, conflict detection, missed schedule alert)

## Phase 7: Gemini AI Content Assistant & Folder Watcher
- [ ] Integrasi `google-genai` (Title, Description, Caption, Hashtags, SEO Keywords, Hook, CTA, Translation, Grammar, Summary, Platform Optimization — ID & EN)
- [ ] Guardrail: tidak mengarang klaim faktual, tidak menjanjikan viral, semua output bisa diedit
- [ ] Modul Watchdog Folder Watcher (`AUTO-PUBLISHER/{WORKSPACE}/{INCOMING,PROCESSING,READY,PUBLISHED,FAILED}`) dengan file-copy completion check, SHA-256 dedup, toggle on/off, tanpa hapus file asli
- [ ] UI AI Content Assistant & Automation

## Phase 8: Analytics, Notifications, Settings & Chrome Extension
- [ ] Analytics Dashboard berbasis data asli API resmi (tampilkan `N/A` + alasan jika belum ada izin/data, tanpa dummy analytics)
- [ ] Notification Center (in-app + Web Notification API + opsional Telegram/SMTP)
- [ ] API Configuration Page (step-by-step guide, masked secrets, copy redirect URI, test connection, token expiry)
- [ ] Activity Logs, Social Accounts, Channel Management, Settings (termasuk DB backup)
- [ ] Chrome Extension Manifest V3 (`browser-extension/`)

## Phase 9: Testing, Security Audit, Docker & Documentation
- [ ] Unit tests, API tests, OAuth flow tests, Scheduler tests, Duplicate prevention tests, Token expiration tests, Upload failure recovery tests
- [ ] Frontend tests (Vitest) & production build verification
- [ ] Security audit checklist & hardening
- [ ] `Dockerfile` (backend & frontend) + `docker-compose.yml` + `.env.example` + `.gitignore`
- [ ] Skrip instalasi & jalankan untuk macOS, Linux, Windows (`scripts/`)
- [ ] Dokumentasi Bahasa Indonesia (`README.md`, `docs/API_SETUP_GUIDE.md`, `docs/USER_MANUAL.md`, `docs/TROUBLESHOOTING.md`, `docs/DEPLOYMENT_GUIDE.md`)
