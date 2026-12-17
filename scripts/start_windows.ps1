$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
Write-Host "=== Menjalankan SocialPilot Studio (mode server) ==="

Write-Host "[1/2] Membangun frontend versi produksi (sekali, sekitar 10-30 detik)..."
Set-Location "$RootDir\frontend"
npm run build
Set-Location "$RootDir"

Write-Host "[2/2] Menyalakan backend dan frontend..."
Write-Host "Backend  : http://localhost:8000"
Write-Host "Frontend : http://localhost:5173"

$backend = Start-Process -FilePath "$RootDir\backend\.venv\Scripts\uvicorn.exe" -ArgumentList "app.main:app --host 0.0.0.0 --port 8000" -WorkingDirectory "$RootDir\backend" -PassThru
$frontend = Start-Process -FilePath "npm.cmd" -ArgumentList "run preview -- --host 0.0.0.0 --port 5173 --strictPort" -WorkingDirectory "$RootDir\frontend" -PassThru

try {
    Wait-Process -Id $backend.Id, $frontend.Id
} finally {
    if (-not $backend.HasExited) { Stop-Process -Id $backend.Id -Force }
    if (-not $frontend.HasExited) { Stop-Process -Id $frontend.Id -Force }
}
