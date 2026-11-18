# Start backend (port 8000) and frontend (port 5173) on Windows.
#   .\scripts\start.ps1 -Mock     # force mock mode for this run
#   .\scripts\start.ps1 -Live     # force live mode for this run
param([switch]$Mock, [switch]$Live)
$root = Split-Path -Parent $PSScriptRoot
if ($Mock) { $env:APP_MODE = "mock" }
if ($Live) { $env:APP_MODE = "live" }
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\backend'; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000"
Start-Process powershell -ArgumentList "-NoExit", "-Command", "Set-Location '$root\frontend'; npm.cmd run dev"
Start-Sleep -Seconds 6
Start-Process "http://localhost:5173"
Write-Host "Backend: http://127.0.0.1:8000/docs   Frontend: http://localhost:5173   (access code: jetstream-demo)"
