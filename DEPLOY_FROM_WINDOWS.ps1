$ErrorActionPreference = "Stop"
$script = Join-Path $PSScriptRoot "deployment\Deploy-PueblaRide.ps1"
Write-Host "Puebla Ride v3.6 - despliegue VPS + Cloudflare + HTTPS" -ForegroundColor Cyan
Write-Host "Ejemplo:" -ForegroundColor Yellow
Write-Host '.\DEPLOY_FROM_WINDOWS.ps1 -RootDomain "pueblaride.mx" -Hostname "app.pueblaride.mx" -VpsIp "203.0.113.10" -SshUser "root"'
& $script @args
