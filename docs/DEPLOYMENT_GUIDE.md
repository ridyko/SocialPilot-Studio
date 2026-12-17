# Panduan Deployment Production (Docker & VPS)

Untuk menjalankan **SocialPilot Studio** secara 24/7 (termasuk Persistent Scheduler & Folder Watcher agar tidak terpengaruh komputer lokal yang mati), gunakan Docker Compose dengan PostgreSQL.

## 1. Siapkan Environment Production
```bash
cp .env.example .env
```
Edit `.env` dan pastikan:
- `APP_ENV=production`
- `APP_DEBUG=false`
- `APP_SECRET_KEY` diisi string acak minimal 48 karakter.
- `APP_ENCRYPTION_KEY` diisi kunci Fernet valid (`python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`).
- `FRONTEND_URL=https://domain-anda.com`
- `BACKEND_URL=https://domain-anda.com`
- Perbarui semua `*_REDIRECT_URI` menjadi `https://domain-anda.com/api/v1/oauth/<provider>/callback` dan daftarkan di konsol Google, Meta, dan TikTok.

## 2. Jalankan dengan Docker Compose
```bash
docker compose up -d --build
```

## 3. Reverse Proxy HTTPS (Caddy / Nginx)
Pasang reverse proxy HTTPS (mis. Caddy atau Nginx + Certbot) di depan port `5173` karena OAuth 2.0 produksi dan cookie `Secure` membutuhkan HTTPS.
