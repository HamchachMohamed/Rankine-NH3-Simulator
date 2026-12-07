$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting Backend (FastAPI on http://127.0.0.1:8000)..." -ForegroundColor Cyan
$backendCmd = "Set-Location '$root\backend'; `$env:PYTHONPATH='.'; python -m uvicorn api.main:app --host 127.0.0.1 --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $backendCmd

Write-Host "Starting Frontend (Vite on http://localhost:5173)..." -ForegroundColor Green
$frontendCmd = "Set-Location '$root\frontend'; npm run dev"
Start-Process powershell -ArgumentList "-NoExit", "-Command", $frontendCmd
