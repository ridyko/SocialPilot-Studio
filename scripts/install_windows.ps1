$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
Write-Host "=== SocialPilot Studio - Instalasi Windows ==="

if (-not (Test-Path "$RootDir\.env")) {
    Copy-Item "$RootDir\.env.example" "$RootDir\.env"
    Write-Host "File .env dibuat dari .env.example."
}

Write-Host "[1/3] Menyiapkan Python virtual environment dan dependensi backend..."
Set-Location "$RootDir\backend"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\pip.exe install -r requirements.txt

Write-Host "[2/3] Menjalankan migrasi database Alembic..."
.\.venv\Scripts\alembic.exe upgrade head

Write-Host "[3/3] Memasang dependensi frontend..."
Set-Location "$RootDir\frontend"
npm install

Set-Location "$RootDir"
Write-Host "=== Instalasi selesai! Jalankan .\scripts\start_windows.ps1 untuk memulai aplikasi. ==="
