#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "=== SocialPilot Studio — Instalasi macOS / Linux ==="

command -v python3 >/dev/null || { echo "Error: python3 tidak ditemukan."; exit 1; }
command -v node >/dev/null || { echo "Error: node tidak ditemukan."; exit 1; }
command -v npm >/dev/null || { echo "Error: npm tidak ditemukan."; exit 1; }
command -v ffmpeg >/dev/null || echo "Peringatan: ffmpeg belum terpasang (diperlukan untuk validasi & thumbnail video)."

if [ ! -f "$ROOT_DIR/.env" ]; then
  cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
  echo "File .env dibuat dari .env.example."
fi

echo "[1/3] Menyiapkan Python virtual environment & dependensi backend..."
cd "$ROOT_DIR/backend"
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

echo "[2/3] Menjalankan migrasi database Alembic..."
.venv/bin/alembic upgrade head

echo "[3/3] Memasang dependensi frontend..."
cd "$ROOT_DIR/frontend"
npm install

echo "=== Instalasi selesai! Jalankan ./scripts/start_unix.sh untuk memulai aplikasi. ==="
