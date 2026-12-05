<#
.SYNOPSIS
  Public demo from this Windows PC: Django (waitress) serves the API, admin, static files AND the built React app on one
  local port; a Cloudflare quick tunnel publishes it at https://<random>.trycloudflare.com.

.DESCRIPTION
  1. checks PostgreSQL is listening on port 7000
  2. builds the frontend (skip with -SkipBuild), runs migrate + collectstatic
  3. starts waitress on 127.0.0.1:<Port> (single origin: SPA + /api + /admin + /static; /media is never served)
  4. starts `cloudflared tunnel --url http://localhost:<Port>` and prints the public URL
  Ctrl+C (or closing the window) stops the tunnel and the backend. The URL changes on every start and only works
  while this PC is on. Settings come from backend/.env (DEBUG=False, ALLOWED_HOSTS/CSRF for .trycloudflare.com,
  SPA_DIST=.../frontend/dist) - see docs/DEPLOYMENT.md "Public demo via Cloudflare Tunnel".

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\start_public_demo.ps1
  powershell -ExecutionPolicy Bypass -File scripts\start_public_demo.ps1 -SkipBuild -Port 8080
#>
param(
    [int]$Port = 8080,
    [switch]$SkipBuild,
    [switch]$Reseed
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"
$logs = Join-Path $root "logs"
$python = Join-Path $backend ".venv\Scripts\python.exe"
New-Item -ItemType Directory -Force $logs | Out-Null

function Say($msg, $color = "Cyan") { Write-Host "==> $msg" -ForegroundColor $color }

# --- 1. PostgreSQL
Say "Checking PostgreSQL on localhost:7000"
$pg = Test-NetConnection -ComputerName localhost -Port 7000 -WarningAction SilentlyContinue
if (-not $pg.TcpTestSucceeded) { throw "PostgreSQL is not reachable on port 7000. Start the PostgreSQL service first." }

# --- port must be free
if (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) {
    throw "Port $Port is already in use. Stop that process or pass -Port <other>."
}

# --- cloudflared
$cloudflared = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $cloudflared) {
    foreach ($c in "C:\Program Files (x86)\cloudflared\cloudflared.exe", "C:\Program Files\cloudflared\cloudflared.exe") {
        if (Test-Path $c) { $cloudflared = $c; break }
    }
}
if (-not $cloudflared) { throw "cloudflared.exe not found (install it or add it to PATH)." }

# --- 2. build + Django prep
if (-not $SkipBuild) {
    Say "Building the frontend (npm run build)"
    Push-Location $frontend
    try { & npm.cmd run build | Out-Host; if ($LASTEXITCODE -ne 0) { throw "frontend build failed" } } finally { Pop-Location }
}
if (-not (Test-Path (Join-Path $frontend "dist\index.html"))) { throw "frontend/dist/index.html missing - run without -SkipBuild." }

Push-Location $backend
try {
    Say "Applying migrations and collecting static files"
    & $python manage.py migrate --noinput | Out-Host
    & $python manage.py collectstatic --noinput | Out-Host
    if ($Reseed) {
        Say "Resetting demo data (reset_demo --yes --reseed)"
        $env:ALLOW_DEMO_RESET = "True"
        & $python manage.py reset_demo --yes --reseed | Out-Host
    }
} finally { Pop-Location }

# --- 3. backend (waitress, single origin)
Say "Starting backend + SPA on http://127.0.0.1:$Port (waitress)"
$backendProc = Start-Process -FilePath $python -WorkingDirectory $backend -PassThru -WindowStyle Hidden `
    -ArgumentList @("-m", "waitress", "--listen=127.0.0.1:$Port", "--threads=8", "--channel-timeout=120",
                    # cloudflared connects from 127.0.0.1: trust its X-Forwarded-Proto/For so Django sees https
                    # (correct absolute URLs, secure cookies) and the real client IP (throttling, audit log).
                    "--trusted-proxy=127.0.0.1", "--trusted-proxy-count=1",
                    '--trusted-proxy-headers="x-forwarded-proto x-forwarded-for"',
                    "--clear-untrusted-proxy-headers",
                    "config.wsgi:application") `
    -RedirectStandardOutput (Join-Path $logs "backend.out.log") -RedirectStandardError (Join-Path $logs "backend.err.log")

$ok = $false
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 1
    try {
        $r = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$Port/api/public/benadir" -TimeoutSec 5
        if ($r.StatusCode -eq 200) { $ok = $true; break }
    } catch { }
    if ($backendProc.HasExited) { break }
}
if (-not $ok) {
    if (-not $backendProc.HasExited) { Stop-Process -Id $backendProc.Id -Force }
    throw "Backend did not become healthy. See logs\backend.err.log"
}
Say "Backend healthy" "Green"

# --- 4. tunnel
$tunnelLog = Join-Path $logs "tunnel.log"
Remove-Item $tunnelLog -ErrorAction SilentlyContinue
Say "Starting Cloudflare quick tunnel"
$tunnelProc = Start-Process -FilePath $cloudflared -PassThru -WindowStyle Hidden `
    -ArgumentList @("tunnel", "--no-autoupdate", "--url", "http://localhost:$Port") `
    -RedirectStandardError $tunnelLog -RedirectStandardOutput (Join-Path $logs "tunnel.out.log")

$url = $null
for ($i = 0; $i -lt 60 -and -not $url; $i++) {
    Start-Sleep -Seconds 1
    if (Test-Path $tunnelLog) {
        $m = Select-String -Path $tunnelLog -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" -AllMatches | Select-Object -First 1
        if ($m) { $url = $m.Matches[0].Value }
    }
}
if (-not $url) {
    Stop-Process -Id $tunnelProc.Id, $backendProc.Id -Force -ErrorAction SilentlyContinue
    throw "No tunnel URL after 60 s. See logs\tunnel.log"
}
Set-Content -Path (Join-Path $logs "public_url.txt") -Value $url -Encoding ascii

Write-Host ""
Write-Host "  ================================================================" -ForegroundColor Green
Write-Host "   PUBLIC DEMO URL:  $url" -ForegroundColor Green
Write-Host "   Swagger:          $url/api/docs/" -ForegroundColor Green
Write-Host "   Demo accounts:    docs/DEMO_ACCOUNTS.md (password Demo@12345)" -ForegroundColor Green
Write-Host "   Works only while this PC and this window are running." -ForegroundColor Green
Write-Host "  ================================================================" -ForegroundColor Green
Write-Host ""
Write-Host "PUBLIC_URL=$url"

try {
    Wait-Process -Id $tunnelProc.Id
} finally {
    Say "Stopping backend" "Yellow"
    Stop-Process -Id $backendProc.Id -Force -ErrorAction SilentlyContinue
    Stop-Process -Id $tunnelProc.Id -Force -ErrorAction SilentlyContinue
}
