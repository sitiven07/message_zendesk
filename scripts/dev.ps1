# Desarrollo local sin Docker (Windows PowerShell).
#   .\scripts\dev.ps1 setup   -> venv + dependencias (lock con hashes) + npm + migraciones + datos demo
#   .\scripts\dev.ps1 run     -> backend :8000 + widget :5173 + panel :5174 (cierra la ventana para detener)
#   .\scripts\dev.ps1 lan     -> igual que run pero escucha en 0.0.0.0 (accesible desde la red local)
param([ValidateSet("setup", "run", "lan")][string]$Command = "run")
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Venv = Join-Path $Root "infra\backend\.venv"
$Py = Join-Path $Venv "Scripts\python.exe"

function Import-LocalEnv {
    $envFile = Join-Path $Root ".env.local"
    if (-not (Test-Path $envFile)) { Copy-Item (Join-Path $Root ".env.local.example") $envFile }
    foreach ($line in Get-Content $envFile) {
        if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$') {
            [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2].Trim(), "Process")
        }
    }
}

if ($Command -eq "setup") {
    if (-not (Test-Path $Py)) { python -m venv $Venv }
    & $Py -m pip install -q --upgrade pip
    & $Py -m pip install -q --require-hashes -r (Join-Path $Root "infra\backend\requirements-dev.txt")
    Push-Location $Root; npm install --no-audit --no-fund; Pop-Location
    Import-LocalEnv
    Push-Location (Join-Path $Root "infra\backend")
    & $Py manage.py migrate --noinput
    & $Py manage.py seed_support --demo
    Pop-Location
    Write-Host "Listo. Ejecuta: .\scripts\dev.ps1 run"
    exit 0
}

Import-LocalEnv

if ($Command -eq "lan") {
    $ip = (Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.PrefixOrigin -eq "Dhcp" -or ($_.PrefixOrigin -eq "Manual" -and $_.IPAddress -notmatch "^127\." -and $_.IPAddress -notmatch "^169\.254\.") } | Select-Object -First 1).IPAddress
    if (-not $ip) { $ip = "192.168.8.235" }
    Write-Host "LAN: http://$ip`:8000 (backend) · http://$ip`:5173 (widget) · http://$ip`:5174 (panel)"
    $backend = Start-Process -PassThru -NoNewWindow -WorkingDirectory (Join-Path $Root "infra\backend") -FilePath $Py `
        -ArgumentList "-m", "uvicorn", "config.asgi:application", "--reload", "--host", "0.0.0.0", "--port", "8000"
    $widget = Start-Process -PassThru -NoNewWindow -WorkingDirectory $Root -FilePath "npm.cmd" -ArgumentList "run", "dev:widget:lan"
    $desk = Start-Process -PassThru -NoNewWindow -WorkingDirectory $Root -FilePath "npm.cmd" -ArgumentList "run", "dev:desk:lan"
    Write-Host "Panel agentes http://$ip`:5174 (ana / wuala1234) - Admin http://$ip`:8000/admin"
    try { Wait-Process -Id $backend.Id }
    finally { foreach ($p in @($backend, $widget, $desk)) { if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force } } }
    exit 0
}

$backend = Start-Process -PassThru -NoNewWindow -WorkingDirectory (Join-Path $Root "infra\backend") -FilePath $Py `
    -ArgumentList "-m", "uvicorn", "config.asgi:application", "--reload", "--port", "8000"
$widget = Start-Process -PassThru -NoNewWindow -WorkingDirectory $Root -FilePath "npm.cmd" -ArgumentList "run", "dev:widget"
$desk = Start-Process -PassThru -NoNewWindow -WorkingDirectory $Root -FilePath "npm.cmd" -ArgumentList "run", "dev:desk"
Write-Host "Widget http://localhost:5173 - Panel http://localhost:5174 (ana / wuala1234) - Admin http://localhost:8000/admin"
try { Wait-Process -Id $backend.Id }
finally { foreach ($p in @($backend, $widget, $desk)) { if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force } } }
