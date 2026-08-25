[CmdletBinding()]
param(
    [string]$KeyPath = "$HOME\.ssh\puebla_ride_vps"
)
$ErrorActionPreference = "Stop"
if (-not (Get-Command ssh-keygen -ErrorAction SilentlyContinue)) {
    throw "OpenSSH Client no está instalado. En Windows: Settings > Optional Features > OpenSSH Client."
}
$dir = Split-Path -Parent $KeyPath
New-Item -ItemType Directory -Force -Path $dir | Out-Null
if (-not (Test-Path $KeyPath)) {
    & ssh-keygen -t ed25519 -a 100 -f $KeyPath -C "puebla-ride-vps"
    if ($LASTEXITCODE -ne 0) { throw "ssh-keygen falló." }
} else {
    Write-Host "La llave ya existe: $KeyPath" -ForegroundColor Yellow
}
Write-Host "`nLLAVE PÚBLICA PARA PEGAR AL CREAR EL VPS:" -ForegroundColor Cyan
Get-Content "$KeyPath.pub"
Write-Host "`nLlave privada: $KeyPath" -ForegroundColor Green
Write-Host "No compartas la llave privada."
