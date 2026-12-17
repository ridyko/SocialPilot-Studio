#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
echo "=== Menjalankan SocialPilot Studio ==="
echo "Backend  : http://localhost:8000 (API Docs: http://localhost:8000/docs)"
echo "Frontend : http://localhost:5173"
echo "Tekan Ctrl+C untuk menghentikan kedua server."

trap 'kill 0' EXIT

(cd "$ROOT_DIR/backend" && .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --reload-dir app) &
(cd "$ROOT_DIR/frontend" && npm run dev -- --host) &

wait
