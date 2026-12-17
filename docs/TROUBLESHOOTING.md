# Panduan Pemecahan Masalah (Troubleshooting)

## 1. Video YouTube Terkunci sebagai "Private"
- **Penyebab**: Proyek Google Cloud API belum lolos *YouTube API Compliance Audit*.
- **Solusi**: SocialPilot Studio secara jujur menampilkan status privasi aktual dari YouTube. Ajukan audit melalui Google Cloud Console atau ubah privasi manual di YouTube Studio sampai audit disetujui.

## 2. Error "Instagram URL-based publishing membutuhkan URL HTTPS publik (bukan localhost)"
- **Penyebab**: Server Meta tidak dapat mengakses file di `http://localhost:8000`.
- **Solusi**: Untuk Instagram Reels, sistem otomatis menggunakan **Resumable Upload** ke `rupload.facebook.com`. Untuk unggahan foto/URL-based, konfigurasikan `public_media_base_url` di **Settings** dengan URL HTTPS publik (Cloudflare R2, AWS S3, atau VPS HTTPS).

## 3. TikTok Direct Post Ditolak atau Hanya `SELF_ONLY`
- **Penyebab**: Aplikasi TikTok belum lolos *Content Posting API Audit* atau privasi tidak sesuai opsi `creator_info`.
- **Solusi**: Gunakan mode **TikTok Inbox / Draft** atau **Manual Publishing** di Universal Post Composer sampai audit TikTok disetujui.

## 4. Jadwal Publikasi Terlewat (Missed Schedule)
- **Penyebab**: Komputer lokal dimatikan atau sleep saat waktu jadwal tiba.
- **Solusi**: Saat aplikasi menyala kembali, scheduler akan mengirim notifikasi *Jadwal publikasi sempat terlewat* dan memproses antrean. Untuk operasi 24/7 tanpa henti, deploy SocialPilot Studio ke VPS menggunakan Docker Compose.

## 5. FFmpeg / FFprobe Tidak Ditemukan
- **macOS**: `brew install ffmpeg`
- **Ubuntu/Debian**: `sudo apt install ffmpeg`
- **Windows**: `winget install Gyan.FFmpeg` lalu restart terminal.
