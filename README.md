# SocialPilot Studio

**SocialPilot Studio** adalah aplikasi web *Social Media Management & Automatic Content Publisher* yang aman, modular, dan terintegrasi langsung dengan **API resmi** YouTube, Instagram (Meta), TikTok, Facebook Pages (Meta), dan Google Gemini AI.

---

## Fitur Utama

- **Dashboard SaaS Modern (16 Menu Navigasi)**: Dark & Light mode, responsive desktop & mobile, workspace switcher, notification center, dan toast notifications.
- **Multi-Workspace Tanpa Batas**: Siap pakai dengan dua workspace awal yang dapat diedit:
  - **BIRUNATIKA** (Technology, Science, Everyday Technology Facts · Indonesia · Indonesian · `Asia/Jakarta`)
  - **Bloxdayo Studio** (3D Block Animation, Daily Life, Comedy · United States · English · `America/New_York`)
- **Integrasi API Resmi (Tanpa Simulasi / Tanpa Bypass)**:
  - **YouTube Data API v3 & Analytics API** (OAuth 2.0 PKCE, 2-step resumable upload, Shorts & video panjang, thumbnail, playlist, scheduled `publishAt`, verifikasi status privasi aktual).
  - **Instagram Graph API** (Business/Creator eligibility, Resumable Upload untuk Reels via `rupload.facebook.com`, validasi ketat menolak `localhost` untuk URL-based upload, container polling, `content_publishing_limit`, Insights).
  - **Facebook Graph API** (Page selection, 3-step Page Reels, Page Video, scheduled publishing, Page Insights).
  - **TikTok Content Posting API v2** (OAuth 2.0 PKCE, wajib `/creator_info/query/`, Direct Post & Inbox/Draft, commercial content disclosure, fallback `Awaiting Manual Publishing` untuk aplikasi belum diaudit).
  - **Google Gemini API (`google-genai`)** (Title, Description, Caption, Hashtags, SEO, Hooks, CTA, Translation, Grammar, Summary dalam ID & EN dengan guardrail faktual).
- **FFmpeg & FFprobe**: Validasi MP4/codec/audio, deteksi durasi/resolusi/rasio aspek (9:16, 16:9, 1:1), thumbnail otomatis, deteksi duplikasi SHA-256, serta kompresi/konversi opsional (hanya atas persetujuan pengguna, tidak pernah mengubah file asli).
- **Automatic Folder Watcher (`Watchdog`)**: Memantau `storage/AUTO-PUBLISHER/<WORKSPACE>/INCOMING` → `PROCESSING` → `READY` → `PUBLISHED`/`FAILED` tanpa menghapus file video asli.
- **Persistent Upload Queue & Scheduler**: 12 status job, crash recovery, exponential backoff, pre-check duplikasi sebelum retry, Content Calendar drag-and-drop, dukungan timezone DST.
- **Keamanan**: Enkripsi Fernet untuk token & secret, PBKDF2-SHA256 600.000 iterasi, `HttpOnly` session cookies, CSRF protection, rate limiting, audit log, dan masking data sensitif.
- **Chrome Extension (Manifest V3)**: Modul pendamping di `browser-extension/` untuk akses cepat antrean dan quick upload ke backend.

---

## Cara Instalasi & Menjalankan Secara Lokal

### Prasyarat
- Python 3.11+ (teruji di Python 3.13)
- Node.js 20+ & npm
- FFmpeg & FFprobe tersedia di `PATH`

### macOS & Linux
```bash
cd socialpilot-studio
./scripts/install_unix.sh
./scripts/start_unix.sh
```

### Windows (PowerShell)
```powershell
cd socialpilot-studio
.\scripts\install_windows.ps1
.\scripts\start_windows.ps1
```

Buka browser di **http://localhost:5173** (Backend API & Swagger Docs: **http://localhost:8000/docs**).

---

## Status Fitur & Kesiapan Integrasi Nyata

| Modul | Status Implementasi | Catatan Pengujian & Persyaratan Eksternal |
|---|---|---|
| Core Backend, DB (17 tabel + Alembic), Auth, Workspaces | Selesai & Teruji (`pytest`) | Siap digunakan langsung secara lokal. |
| Media Library, FFmpeg/FFprobe, SHA-256 Dedup, Composer | Selesai & Teruji (`pytest`) | Teruji dengan video MP4 nyata hasil FFmpeg. |
| Upload Queue, Persistent Scheduler, Calendar, Folder Watcher | Selesai & Teruji (`pytest`) | Scheduler lokal berhenti jika komputer dimatikan (deploy ke VPS/Docker untuk 24/7). |
| YouTube Data API v3 & Analytics | Kode Resmi Selesai (Menunggu Kredensial Pengguna) | Membutuhkan Google Cloud Client ID/Secret & OAuth consent; proyek belum diaudit dapat dibatasi privasi. |
| Instagram & Facebook (Meta Graph API) | Kode Resmi Selesai (Menunggu Kredensial Pengguna) | Membutuhkan Meta App ID/Secret, Instagram Business Account, dan App Review untuk mode Live. |
| TikTok Content Posting API v2 | Kode Resmi Selesai (Menunggu Kredensial Pengguna) | Membutuhkan TikTok Client Key/Secret; Direct Post publik wajib lulus TikTok Audit (tersedia fallback Inbox/Manual). |
| Google Gemini AI Content Assistant | Kode Resmi Selesai (Menunggu API Key Pengguna) | Masukkan `GEMINI_API_KEY` di menu **API Configuration** untuk mulai digunakan. |
| Analytics Dashboard | Selesai & Teruji | Menampilkan `N/A` beserta alasan sampai akun dihubungkan & disinkronkan dari API resmi. |
| Chrome Extension (Manifest V3) | Selesai | Pasang via `chrome://extensions/` → Load unpacked (`browser-extension/`). |

---

## Dokumentasi Lengkap

- [Panduan Konfigurasi API (YouTube, Meta, TikTok, Gemini)](docs/API_SETUP_GUIDE.md)
- [Buku Panduan Pengguna (User Manual)](docs/USER_MANUAL.md)
- [Panduan Deployment (Docker & VPS)](docs/DEPLOYMENT_GUIDE.md)
- [Panduan Pemecahan Masalah (Troubleshooting)](docs/TROUBLESHOOTING.md)
- [Persyaratan Resmi API Platform](API_REQUIREMENTS.md)
