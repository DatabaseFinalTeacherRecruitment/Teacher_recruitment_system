# Turn off Tailscale Funnel and stop both sites.
# Run:  powershell -ExecutionPolicy Bypass -File backend\scripts\stop_remote_test.ps1
$ts = "C:\Program Files\Tailscale\tailscale.exe"
& $ts funnel reset | Out-Null
Write-Host "Tailscale Funnel: off"

foreach ($port in 41251, 41252) {
    $conns = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
    foreach ($procId in ($conns.OwningProcess | Sort-Object -Unique)) {
        Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
        Write-Host "Stopped site on port $port (process $procId)"
    }
}
Write-Host "Remote test is OFF"
