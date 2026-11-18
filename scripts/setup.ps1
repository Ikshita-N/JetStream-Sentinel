# One-time setup on Windows (PowerShell). Run from the project root:  .\scripts\setup.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Write-Host "== Backend ==" -ForegroundColor Cyan
Set-Location "$root\backend"
if (-not (Test-Path ".venv")) { py -3 -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path ".env")) { Copy-Item "$root\.env.example" ".env" }
Write-Host "== Frontend ==" -ForegroundColor Cyan
Set-Location "$root\frontend"
npm.cmd install
Set-Location $root
Write-Host "Setup complete. Start with:  .\scripts\start.ps1 -Mock" -ForegroundColor Green
