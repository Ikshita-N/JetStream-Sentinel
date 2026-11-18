# Run all automated checks on Windows.
$root = Split-Path -Parent $PSScriptRoot
Set-Location "$root\backend"; & .\.venv\Scripts\python.exe -m pytest -q
Set-Location "$root\frontend"; npm.cmd test -- --run; npm.cmd run build
Set-Location $root
