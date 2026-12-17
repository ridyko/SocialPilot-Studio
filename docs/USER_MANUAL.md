# Buku Panduan Pengguna — SocialPilot Studio

## 1. Setup Awal & Login
Saat pertama kali membuka `http://localhost:5173`, buat akun Administrator pertama. Dua workspace awal (**BIRUNATIKA** dan **Bloxdayo Studio**) beserta struktur folder `storage/AUTO-PUBLISHER/` sudah otomatis dibuat.

## 2. Mengelola Workspace & Akun
- Ganti workspace aktif melalui dropdown **Workspace** di bilah atas.
- Tambah atau kelola workspace tanpa batas di menu **Channel Management**.
- Hubungkan banyak akun YouTube, Instagram, TikTok, dan Facebook Page di menu **Social Accounts** (pastikan kredensial API sudah diisi di **API Configuration**).

## 3. Media Library & Validasi Video
- Seret & lepaskan file video/gambar ke **Media Library**.
- Sistem otomatis menghitung hash SHA-256 (mencegah duplikasi), membaca metadata dengan **FFprobe** (resolusi, durasi, rasio 9:16/16:9/1:1, codec), dan membuat thumbnail dengan **FFmpeg**.
- Jika perlu optimasi ke MP4 H.264/AAC, klik **Optimasi MP4** — sistem meminta konfirmasi dan selalu menyimpan salinan baru tanpa mengubah video asli.

## 4. Membuat & Menjadwalkan Konten (Universal Post Composer)
- Buka **Create Post**, pilih atau unggah video, lalu centang platform tujuan (YouTube, Instagram, TikTok, Facebook).
- Sesuaikan judul, deskripsi, caption, hashtag, privasi, dan waktu jadwal secara terpisah untuk tiap platform.
- Klik **Bantu Isi Metadata (Gemini AI)** untuk membuat draf judul/caption/hashtag yang dapat diedit.
- Sebelum dipublikasikan atau dijadwalkan, tinjau dialog **Review & Persetujuan Publikasi** dan centang konfirmasi persetujuan.

## 5. Folder Watcher (`AUTO-PUBLISHER`)
- Buka menu **Automation**, aktifkan **Watcher ON** pada workspace yang diinginkan.
- Taruh file video baru di `storage/AUTO-PUBLISHER/BIRUNATIKA/INCOMING/` (atau `BLOXDAYO/INCOMING/`).
- Video akan otomatis dipindahkan `INCOMING → PROCESSING → READY`, divalidasi, dibuatkan metadata AI (jika aktif), dan masuk antrean persetujuan tanpa pernah menghapus file asli.

## 6. Content Calendar, Queue & Analytics
- Seret kartu jadwal pada **Content Calendar** ke tanggal lain untuk reschedule cepat.
- Pantau progres, retry, pause/resume antrean di **Upload Queue**, **Scheduled Posts**, **Published Posts**, dan **Failed Posts**.
- Buka **Analytics** lalu klik **Sync dari API Resmi** untuk menarik statistik asli (menampilkan `N/A` jika izin analitik belum aktif).
