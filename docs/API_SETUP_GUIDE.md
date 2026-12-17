# Panduan Setup API Resmi — SocialPilot Studio

Buka menu **API Configuration** di dashboard SocialPilot Studio untuk memasukkan kredensial berikut secara terenkripsi.

## 1. YouTube Data API v3 & YouTube Analytics API
1. Masuk ke [Google Cloud Console](https://console.cloud.google.com/) dan buat project baru.
2. Aktifkan **YouTube Data API v3** dan **YouTube Analytics API** di *APIs & Services > Library*.
3. Konfigurasikan **OAuth consent screen** (External / Testing) lalu tambahkan email Google Anda di daftar **Test users**.
4. Buat kredensial **OAuth client ID** bertipe **Web application**.
5. Tambahkan Authorized redirect URI:
   `http://localhost:8000/api/v1/oauth/youtube/callback`
6. Salin **Client ID** dan **Client Secret** ke halaman **API Configuration > YOUTUBE**, klik **Simpan Konfigurasi**, lalu hubungkan akun di **Social Accounts**.
7. *Catatan Audit*: Untuk publikasi publik tanpa pembatasan kuota/privasi, ajukan *YouTube API Services Audit*.

## 2. Meta (Instagram Graph API & Facebook Pages)
1. Masuk ke [Meta for Developers](https://developers.facebook.com/) dan buat App bertipe **Business**.
2. Tambahkan produk **Facebook Login for Business** dan **Instagram Graph API**.
3. Di *Facebook Login > Settings*, masukkan Valid OAuth Redirect URI:
   `http://localhost:8000/api/v1/oauth/meta/callback`
4. Pastikan akun Instagram Anda adalah **Instagram Business Account** yang terhubung ke sebuah **Facebook Page**.
5. Masukkan **App ID** dan **App Secret** di **API Configuration > META**, klik **Simpan Konfigurasi**, lalu klik **Connect Instagram & Facebook** di **Social Accounts**.
6. *Hosting Media*: Reels menggunakan **Resumable Upload** langsung ke `rupload.facebook.com`. Untuk foto/URL-based upload, isi `public_media_base_url` dengan URL HTTPS publik (Cloudflare R2/S3/VPS) di menu **Settings** (jangan gunakan `localhost`).

## 3. TikTok Content Posting API v2
1. Masuk ke [TikTok for Developers](https://developers.tiktok.com/), buat App baru, dan aktifkan **Login Kit** + **Content Posting API**.
2. Tambahkan Redirect URI:
   `http://localhost:8000/api/v1/oauth/tiktok/callback`
3. Minta scope `user.info.basic`, `video.upload`, dan `video.publish`.
4. Masukkan **Client Key** dan **Client Secret** di **API Configuration > TIKTOK**.
5. *Catatan Audit*: Sebelum lolos TikTok Audit, Direct Post hanya diizinkan pada mode `SELF_ONLY`. Gunakan mode **TikTok Inbox / Draft** atau **Manual Publishing** sampai audit disetujui.

## 4. Google Gemini API
1. Buka [Google AI Studio](https://aistudio.google.com/) dan buat API Key.
2. Masukkan API Key di **API Configuration > GEMINI**, pilih model `gemini-2.5-flash`, klik **Simpan Konfigurasi**, lalu klik **Test Connection**.
