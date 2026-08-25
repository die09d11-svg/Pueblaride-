[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Hostname,
    [Parameter(Mandatory=$true)][string]$VpsIp,
    [string]$SshUser = "root",
    [int]$SshPort = 22,
    [string]$IdentityFile = ""
)
$ErrorActionPreference = "Continue"
Write-Host "=== DNS ===" -ForegroundColor Cyan
Resolve-DnsName $Hostname -Type A | Format-Table -AutoSize
Write-Host "=== HTTPS ===" -ForegroundColor Cyan
try { Invoke-RestMethod "https://$Hostname/api/health" | ConvertTo-Json -Depth 5 } catch { Write-Error $_ }
Write-Host "=== Docker remoto ===" -ForegroundColor Cyan
$remote = "${SshUser}@${VpsIp}"
$cmd = "cd /opt/puebla_ride && if [ `"`$(id -u)`" -eq 0 ]; then docker compose --env-file .env.prod -f docker-compose.prod.yml ps; else sudo docker compose --env-file .env.prod -f docker-compose.prod.yml ps; fi"
$sshArgs = @("-p", "$SshPort")
if ($IdentityFile) { $sshArgs += @("-i", (Resolve-Path $IdentityFile).Path) }
& ssh @sshArgs $remote $cmd
