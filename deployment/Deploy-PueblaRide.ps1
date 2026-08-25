[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)]
    [ValidatePattern('^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$')]
    [string]$RootDomain,

    [Parameter(Mandatory=$true)]
    [ValidatePattern('^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$')]
    [string]$Hostname,

    [Parameter(Mandatory=$true)]
    [ValidatePattern('^(?:\d{1,3}\.){3}\d{1,3}$')]
    [string]$VpsIp,

    [string]$SshUser = "root",
    [int]$SshPort = 22,
    [string]$IdentityFile = "",
    [switch]$DnsOnly,
    [switch]$SkipCloudflare
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

function Write-Step([string]$Text) {
    Write-Host "`n=== $Text ===" -ForegroundColor Cyan
}

function Assert-Command([string]$Name) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "No encuentro '$Name'. Activa OpenSSH Client en Windows y verifica que tar.exe esté disponible."
    }
}

function Invoke-CfApi {
    param(
        [Parameter(Mandatory=$true)][ValidateSet('GET','POST','PATCH','PUT','DELETE')][string]$Method,
        [Parameter(Mandatory=$true)][string]$Path,
        $Body = $null
    )
    $uri = "https://api.cloudflare.com/client/v4$Path"
    $params = @{
        Uri = $uri
        Method = $Method
        Headers = $script:CfHeaders
    }
    if ($null -ne $Body) {
        $params.ContentType = "application/json"
        $params.Body = ($Body | ConvertTo-Json -Depth 10 -Compress)
    }
    $response = Invoke-RestMethod @params
    if (-not $response.success) {
        $messages = @($response.errors | ForEach-Object { $_.message }) -join "; "
        throw "Cloudflare API rechazó la operación: $messages"
    }
    return $response
}

function Set-CfDnsRecord([bool]$Proxied) {
    $encodedName = [uri]::EscapeDataString($Hostname)
    $existing = Invoke-CfApi -Method GET -Path "/zones/$script:ZoneId/dns_records?type=A&name=$encodedName"
    $body = @{
        type = "A"
        name = $Hostname
        content = $VpsIp
        ttl = 1
        proxied = $Proxied
        comment = "Puebla Ride - administrado por deployment/Deploy-PueblaRide.ps1"
    }
    $records = @($existing.result)
    if ($records.Count -gt 0) {
        [void](Invoke-CfApi -Method PATCH -Path "/zones/$script:ZoneId/dns_records/$($records[0].id)" -Body $body)
        Write-Host "DNS actualizado: $Hostname -> $VpsIp (proxied=$Proxied)"
    } else {
        [void](Invoke-CfApi -Method POST -Path "/zones/$script:ZoneId/dns_records" -Body $body)
        Write-Host "DNS creado: $Hostname -> $VpsIp (proxied=$Proxied)"
    }
}

function Set-CfSetting([string]$Setting, [string]$Value) {
    [void](Invoke-CfApi -Method PATCH -Path "/zones/$script:ZoneId/settings/$Setting" -Body @{ value = $Value })
    Write-Host "Cloudflare setting: $Setting = $Value"
}

function Wait-DnsOrigin {
    Write-Step "Esperando que DNS público apunte al VPS"
    for ($i = 0; $i -lt 60; $i++) {
        try {
            $answers = Resolve-DnsName -Name $Hostname -Type A -ErrorAction Stop | Where-Object { $_.Type -eq 'A' }
            if (@($answers | Where-Object { $_.IPAddress -eq $VpsIp }).Count -gt 0) {
                Write-Host "$Hostname ya resuelve a $VpsIp"
                return
            }
        } catch {}
        Start-Sleep -Seconds 2
    }
    throw "El DNS no resolvió a $VpsIp. Verifica que el dominio esté ACTIVO en Cloudflare y que sus nameservers estén configurados."
}

function Wait-Https([string]$Url) {
    for ($i = 0; $i -lt 60; $i++) {
        try {
            $result = Invoke-RestMethod -Uri $Url -Method GET -TimeoutSec 10
            if ($result.status -eq "ok") { return $result }
        } catch {}
        Start-Sleep -Seconds 2
    }
    throw "No pude validar $Url. Revisa DNS, firewall del VPS y logs de Caddy."
}

Assert-Command "ssh"
Assert-Command "scp"
Assert-Command "tar.exe"

$projectRoot = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path (Join-Path $projectRoot "docker-compose.prod.yml"))) {
    throw "No encontré docker-compose.prod.yml. Ejecuta este script desde el ZIP oficial sin mover la carpeta deployment."
}

if (-not $SkipCloudflare) {
    Write-Step "Autenticando con Cloudflare"
    Write-Host "El token NO se guarda en disco. Necesita: Zone/Zone Read, Zone/DNS Edit y Zone/Zone Settings Edit."
    $secureToken = Read-Host "Pega tu Cloudflare API Token" -AsSecureString
    $plainToken = [System.Net.NetworkCredential]::new('', $secureToken).Password
    $script:CfHeaders = @{ Authorization = "Bearer $plainToken" }

    try {
        $zoneName = [uri]::EscapeDataString($RootDomain)
        $zoneResponse = Invoke-CfApi -Method GET -Path "/zones?name=$zoneName"
        $zones = @($zoneResponse.result | Where-Object { $_.name -eq $RootDomain })
        if ($zones.Count -eq 0) {
            throw "No encontré la zona $RootDomain en la cuenta del token. Primero agrega/activa el dominio en Cloudflare."
        }
        if ($zones[0].status -ne "active") {
            throw "La zona $RootDomain está en estado '$($zones[0].status)'. Debes completar el cambio de nameservers antes del despliegue."
        }
        $script:ZoneId = $zones[0].id
        Write-Host "Zona activa encontrada: $RootDomain"

        Write-Step "Creando DNS temporal en modo DNS-only"
        Set-CfDnsRecord -Proxied $false
        Wait-DnsOrigin
    } catch {
        throw
    }
}

Write-Step "Probando acceso SSH al VPS"
$remote = "${SshUser}@${VpsIp}"
$sshArgs = @("-p", "$SshPort", "-o", "ConnectTimeout=12", "-o", "ServerAliveInterval=15")
$scpArgs = @("-P", "$SshPort")
if ($IdentityFile) {
    if (-not (Test-Path $IdentityFile)) { throw "No existe la llave SSH: $IdentityFile" }
    $resolvedIdentity = (Resolve-Path $IdentityFile).Path
    $sshArgs += @("-i", $resolvedIdentity)
    $scpArgs += @("-i", $resolvedIdentity)
}
& ssh @sshArgs $remote "echo PUEBLA_RIDE_SSH_OK"
if ($LASTEXITCODE -ne 0) { throw "No pude entrar por SSH a $remote. Revisa IP, usuario, llave/contraseña y puerto." }

Write-Step "Empaquetando Puebla Ride para producción"
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$archive = Join-Path $env:TEMP "puebla_ride_$stamp.tar.gz"
if (Test-Path $archive) { Remove-Item $archive -Force }
& tar.exe -czf $archive `
    --exclude=.git `
    --exclude=.env `
    --exclude=.env.prod `
    --exclude=node_modules `
    --exclude=backups `
    --exclude=backend/.pytest_cache `
    -C $projectRoot .
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $archive)) { throw "Falló el empaquetado del proyecto." }

$remoteArchive = "/tmp/puebla_ride_deploy_$stamp.tar.gz"
$remoteBootstrap = "/tmp/puebla_ride_server_bootstrap_$stamp.sh"
Write-Step "Subiendo archivos al VPS"
& scp @scpArgs $archive "${remote}:$remoteArchive"
if ($LASTEXITCODE -ne 0) { throw "Falló SCP del proyecto." }
& scp @scpArgs (Join-Path $PSScriptRoot "server-bootstrap.sh") "${remote}:$remoteBootstrap"
if ($LASTEXITCODE -ne 0) { throw "Falló SCP del bootstrap." }

Write-Step "Instalando Docker y desplegando Puebla Ride en el VPS"
$bootstrapArgs = "'$Hostname' '$RootDomain' '$SshPort' '$remoteArchive'"
$remoteCommand = "if [ `"`$(id -u)`" -eq 0 ]; then bash '$remoteBootstrap' $bootstrapArgs; else sudo bash '$remoteBootstrap' $bootstrapArgs; fi"
& ssh @sshArgs -t $remote $remoteCommand
if ($LASTEXITCODE -ne 0) {
    throw "El bootstrap del VPS terminó con error. El DNS se conserva en DNS-only para facilitar diagnóstico."
}

Write-Step "Comprobando HTTPS directo del origen"
$healthUrl = "https://$Hostname/api/health"
$originHealth = Wait-Https -Url $healthUrl
Write-Host "Origen HTTPS saludable: $($originHealth | ConvertTo-Json -Compress)"

if (-not $SkipCloudflare) {
    Write-Step "Activando seguridad y proxy Cloudflare"
    Set-CfSetting -Setting "ssl" -Value "strict"
    Set-CfSetting -Setting "always_use_https" -Value "on"
    Set-CfSetting -Setting "websockets" -Value "on"

    if (-not $DnsOnly) {
        Set-CfDnsRecord -Proxied $true
        Write-Host "Cloudflare Proxy activado para $Hostname"
    } else {
        Write-Warning "-DnsOnly fue solicitado; el A record se queda sin proxy."
    }

    Write-Step "Verificando aplicación pública"
    $publicHealth = Wait-Https -Url $healthUrl
    Write-Host "Puebla Ride público: $($publicHealth | ConvertTo-Json -Compress)"
}

Remove-Item $archive -Force -ErrorAction SilentlyContinue
if (Get-Variable plainToken -ErrorAction SilentlyContinue) { $plainToken = $null }

Write-Host "`n==============================================" -ForegroundColor Green
Write-Host " PUEBLA RIDE PUBLICADO CORRECTAMENTE" -ForegroundColor Green
Write-Host " App:     https://$Hostname" -ForegroundColor Green
Write-Host " Health:  https://$Hostname/api/health" -ForegroundColor Green
Write-Host " Swagger: https://$Hostname/docs" -ForegroundColor Green
Write-Host "==============================================`n" -ForegroundColor Green
