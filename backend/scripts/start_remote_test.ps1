# Start both sites and expose them through Tailscale Funnel (HTTPS, passcode gate).
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File backend\scripts\start_remote_test.ps1
# Stop with:          powershell -ExecutionPolicy Bypass -File backend\scripts\stop_remote_test.ps1
$ErrorActionPreference = "Stop"
$backend = Split-Path -Parent $PSScriptRoot
$python = Join-Path $backend ".venv\Scripts\python.exe"
$front = Join-Path (Split-Path -Parent $backend) "frontend_and_test_backend"
$ts = "C:\Program Files\Tailscale\tailscale.exe"

$passcode = [Environment]::GetEnvironmentVariable("FLASK_SITE_PASSCODE", "User")
if (-not $passcode) { Write-Error "FLASK_SITE_PASSCODE is not set (user environment). Set it first."; exit 1 }
if (-not (Test-Path $python)) { Write-Error "Python venv not found: $python"; exit 1 }
if (-not (Test-NetConnection 127.0.0.1 -Port 5433 -WarningAction SilentlyContinue).TcpTestSucceeded) {
    Write-Error "PostgreSQL on port 5433 is not running."; exit 1
}

# Save a database snapshot first, so a broken test can be rolled back
# (restore: .venv\Scripts\python scripts\db_snapshot.py restore <number>).
& $python (Join-Path $PSScriptRoot "db_snapshot.py") save --label auto-before-remote-test
if ($LASTEXITCODE -ne 0) { Write-Warning "Snapshot failed - continuing without one." }

# Settings for the Flask processes started below (they inherit these).
$env:FLASK_SITE_PASSCODE = $passcode
$env:FLASK_BEHIND_HTTPS = "1"
$env:FLASK_HOST = "127.0.0.1"
Remove-Item Env:FLASK_DEBUG -ErrorAction SilentlyContinue
Remove-Item Env:FLASK_HTTPS -ErrorAction SilentlyContinue

foreach ($site in @(@{file = "admin_app.py"; port = 41251}, @{file = "candidate_app.py"; port = 41252})) {
    if (Get-NetTCPConnection -State Listen -LocalPort $site.port -ErrorAction SilentlyContinue) {
        Write-Host "Port $($site.port) already in use - skipping $($site.file)"
        continue
    }
    Start-Process -FilePath $python -ArgumentList "`"$(Join-Path $front $site.file)`"" `
        -WorkingDirectory $backend -WindowStyle Minimized
}

# Wait until both ports answer.
for ($i = 0; $i -lt 30; $i++) {
    $up = @(41251, 41252 | Where-Object { Get-NetTCPConnection -State Listen -LocalPort $_ -ErrorAction SilentlyContinue })
    if ($up.Count -eq 2) { break }
    Start-Sleep -Seconds 1
}
if ($up.Count -ne 2) { Write-Error "Sites did not start. Check the minimized python windows."; exit 1 }

& $ts funnel --bg --https=443 http://127.0.0.1:41251 | Out-Null
& $ts funnel --bg --https=8443 http://127.0.0.1:41252 | Out-Null

$dns = ((& $ts status --json) | ConvertFrom-Json).Self.DNSName.TrimEnd(".")
Write-Host ""
Write-Host "Remote test is ON"
Write-Host "  Admin site:     https://$dns"
Write-Host "  Candidate site: https://${dns}:8443"
Write-Host "Teammates need the site passcode (you set it; share it privately)."
