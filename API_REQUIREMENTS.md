# API_REQUIREMENTS.md — SocialPilot Studio

Dokumen ini merangkum persyaratan resmi, scope OAuth, batasan platform, dan proses persetujuan/audit untuk seluruh integrasi eksternal di **SocialPilot Studio**. Aplikasi ini **hanya menggunakan API resmi** dan tidak pernah melewati (bypass) pembatasan atau proses audit platform.

---

## 1. YouTube Data API v3 & YouTube Analytics API (Google)

- **Portal Developer**: [Google Cloud Console](https://console.cloud.google.com/)
- **API yang Harus Diaktifkan**:
  - `YouTube Data API v3`
  - `YouTube Analytics API`
- **Kredensial yang Dibutuhkan**:
  - `YOUTUBE_CLIENT_ID`
  - `YOUTUBE_CLIENT_SECRET`
  - Redirect URI default lokal: `http://localhost:8000/api/v1/oauth/youtube/callback`
- **OAuth 2.0 Scopes**:
  - `https://www.googleapis.com/auth/youtube.upload` (upload video)
  - `https://www.googleapis.com/auth/youtube.readonly` (daftar channel, playlist, status video)
  - `https://www.googleapis.com/auth/youtube.force-ssl` (thumbnail & playlist management)
  - `https://www.googleapis.com/auth/yt-analytics.readonly` (data analitik channel/video)
- **Batasan & Persyaratan Audit**:
  - Proyek OAuth dalam mode *Testing* hanya mengizinkan akun yang terdaftar sebagai *Test Users* (maks. 100 pengguna) dan refresh token dapat kedaluwarsa dalam 7 hari.
  - Proyek Google Cloud yang belum lolos *YouTube API Compliance Audit* dapat dibatasi kuota harian (default 10.000 unit/hari) dan dalam kasus tertentu video yang diunggah dapat dikunci sebagai **Private** oleh YouTube.
  - **Perilaku SocialPilot Studio**: Aplikasi selalu memeriksa `status.privacyStatus` aktual dari respons YouTube dan menampilkan status sebenarnya (tidak pernah mengklaim *Public* jika YouTube menguncinya sebagai *Private*).

---

## 2. Instagram API & Facebook Graph API (Meta)

- **Portal Developer**: [Meta for Developers](https://developers.facebook.com/)
- **Versi Graph API**: `v22.0` / `v25.0` (dapat dikonfigurasi via `META_GRAPH_API_VERSION`)
- **Kredensial yang Dibutuhkan**:
  - `META_APP_ID`
  - `META_APP_SECRET`
  - Redirect URI default lokal: `http://localhost:8000/api/v1/oauth/meta/callback`
- **Persyaratan Akun**:
  - **Instagram**: Harus berupa akun **Instagram Business** (atau Creator sesuai dukungan endpoint) yang terhubung ke Facebook Page (untuk Facebook Login for Business) atau menggunakan Instagram Business Login. Akun personal tidak didukung oleh Meta Content Publishing API.
  - **Facebook**: Publikasi hanya didukung untuk **Facebook Pages** (bukan profil personal).
- **Permissions / Scopes yang Dibutuhkan**:
  - Facebook Pages: `pages_show_list`, `pages_read_engagement`, `pages_manage_posts`, `read_insights`
  - Instagram (via Facebook Login): `instagram_basic`, `instagram_content_publish`, `instagram_manage_insights`
- **Batasan & App Review**:
  - Dalam mode *Development*, hanya admin/developer/tester aplikasi yang dapat menghubungkan akun dan menguji publikasi.
  - Untuk penggunaan publik/produksi, Meta mewajibkan **App Review** dan **Business Verification**.
  - **Rate Limit**:
    - Instagram Content Publishing: maks. **100 publikasi per 24 jam** per akun (dipantau via `/{ig-user-id}/content_publishing_limit`).
    - Facebook Page Reels: maks. **30 publikasi per 24 jam** per Page.
  - **Hosting Media**:
    - Untuk **Instagram Reels**, SocialPilot Studio mendukung **Resumable Upload** langsung ke `rupload.facebook.com` tanpa perlu URL publik.
    - Untuk unggahan yang membutuhkan `video_url` / `image_url`, server Meta **tidak dapat mengakses `http://localhost`**. Pengguna wajib mengonfigurasi Public HTTPS Storage URL (mis. Cloudflare R2, S3, atau VPS HTTPS) pada pengaturan aplikasi.

---

## 3. TikTok Content Posting API v2

- **Portal Developer**: [TikTok for Developers](https://developers.tiktok.com/)
- **Kredensial yang Dibutuhkan**:
  - `TIKTOK_CLIENT_KEY`
  - `TIKTOK_CLIENT_SECRET`
  - Redirect URI default lokal: `http://localhost:8000/api/v1/oauth/tiktok/callback`
- **OAuth 2.0 Scopes**:
  - `user.info.basic` (informasi profil kreator)
  - `video.upload` (upload ke TikTok Inbox / Draft via `/v2/post/publish/inbox/video/init/`)
  - `video.publish` (Direct Post via `/v2/post/publish/video/init/`)
- **Persyaratan Wajib TikTok**:
  - Sebelum Direct Post, aplikasi **wajib** memanggil `/v2/post/publish/creator_info/query/` untuk memperoleh opsi privasi (`privacy_level_options`) dan pengaturan komentar/duet/stitch milik kreator.
  - Pengguna wajib memilih tingkat privasi secara eksplisit (tidak boleh dipaksa default ke publik) serta menyetujui pengungkapan konten komersial (*Commercial Content Disclosure*) bila relevan.
- **Batasan & Audit Aplikasi**:
  - Aplikasi yang **belum lolos Content Posting API Audit** hanya dapat mempublikasikan Direct Post dengan status **`SELF_ONLY`** (pribadi) dan terbatas pada akun sandbox.
  - **Perilaku SocialPilot Studio**: Menampilkan status audit TikTok secara transparan. Jika Direct Post publik belum diizinkan, pengguna dapat memilih workflow resmi **TikTok Inbox (Draft)** atau menandai konten sebagai **`Awaiting Manual Publishing`**.

---

## 4. Google Gemini API

- **Portal**: [Google AI Studio](https://aistudio.google.com/)
- **SDK Resmi**: `google-genai` (Python)
- **Kredensial yang Dibutuhkan**:
  - `GEMINI_API_KEY` (disimpan terenkripsi di backend; tidak pernah diekspos ke frontend).
- **Model yang Didukung**:
  - `gemini-2.5-flash` (default, cepat & hemat kuota)
  - `gemini-2.5-pro` (penalaran lebih mendalam)
  - `gemini-2.0-flash`
- **Aturan Penggunaan di SocialPilot Studio**:
  - Hanya menggunakan konteks nyata (nama file, transkrip jika ada, deskripsi pengguna, niche, bahasa, target audiens).
  - Tidak membuat klaim faktual tanpa sumber dan tidak menjanjikan konten viral.
  - Semua hasil AI dapat diedit sepenuhnya oleh pengguna sebelum dipublikasikan.

---

## 5. Integrasi Opsional Notifikasi

- **Telegram Bot API** (opsional): Membutuhkan `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID` untuk mengirim notifikasi status upload/error.
- **Email SMTP** (opsional): Membutuhkan konfigurasi SMTP standar (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`).
