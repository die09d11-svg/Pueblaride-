# Puebla Ride v3.6 — VPS + Cloudflare + HTTPS desde PowerShell

La compra del dominio y la creación inicial del VPS se hacen en los paneles de los proveedores porque implican cuenta, facturación y aceptación de términos. Después de obtener **un dominio activo en Cloudflare** y **la IP pública de un VPS Ubuntu 24.04**, el despliegue puede hacerse prácticamente completo desde PowerShell.

## 1. Preparar una llave SSH en Windows

Desde la carpeta del proyecto:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\deployment\Prepare-SSH-Key.ps1
```

Copia **sólo la llave pública** que imprime el script y agrégala al VPS durante su creación. No compartas `puebla_ride_vps` (sin `.pub`).

## 2. VPS recomendado para piloto

- Ubuntu 24.04 LTS x86_64.
- 4 vCPU / 8 GB RAM recomendado.
- 80 GB o más de SSD/NVMe.
- IPv4 pública.
- Región Ciudad de México si el proveedor la ofrece.
- En el firewall del proveedor deja abiertos TCP 22, 80 y 443. PostgreSQL 5432, Redis 6379 y FastAPI 8000 **no deben quedar públicos**.

Docker Engine se instala automáticamente con el script oficial de este repositorio.

## 3. Dominio y Cloudflare

Puedes registrar un `.mx` o `.com.mx` en Cloudflare Registrar o comprarlo en otro registrador y cambiar sus nameservers a los que Cloudflare indique. La zona debe mostrar estado **Active** antes de continuar.

Crea un **API Token personalizado** en Cloudflare con estas tres capacidades sobre sólo tu zona:

- Zone → Zone → Read
- Zone → DNS → Edit
- Zone → Zone Settings → Edit

El token se pide de forma interactiva como `SecureString`; el script no lo escribe en `.env`, Git ni archivos temporales.

## 4. Desplegar desde PowerShell

Ejemplo usando `pueblaride.mx`, `app.pueblaride.mx` e IP `203.0.113.10`:

```powershell
cd C:\ruta\puebla_ride
Set-ExecutionPolicy -Scope Process Bypass
.\DEPLOY_FROM_WINDOWS.ps1 `
  -RootDomain "pueblaride.mx" `
  -Hostname "app.pueblaride.mx" `
  -VpsIp "203.0.113.10" `
  -SshUser "root" `
  -IdentityFile "$HOME\.ssh\puebla_ride_vps"
```

El script hace, en orden:

1. Verifica la zona activa en Cloudflare.
2. Crea/actualiza `A app.pueblaride.mx -> IP_VPS` inicialmente como **DNS only**.
3. Comprueba propagación DNS.
4. Prueba SSH.
5. Empaqueta y sube el proyecto por SCP.
6. Instala Docker Engine + Compose en Ubuntu si faltan.
7. Configura UFW para SSH/80/443.
8. Genera secretos PostgreSQL/JWT en el VPS sin mostrarlos.
9. Genera VAPID para Web Push y conserva la clave privada en `/opt/puebla_ride/secrets`.
10. Construye FastAPI/React y levanta PostgreSQL/PostGIS, Redis, frontend y Caddy.
11. Espera a que Caddy obtenga un certificado TLS público y verifica `/api/health`.
12. Configura Cloudflare en **Full (strict)**, **Always Use HTTPS** y WebSockets.
13. Activa Cloudflare Proxy (nube naranja) sobre el registro A.
14. Vuelve a verificar la aplicación pública por HTTPS.

Si el despliegue falla antes de HTTPS, el registro permanece temporalmente en DNS-only para facilitar el diagnóstico.

## 5. Verificar después

```powershell
.\deployment\Check-Production.ps1 `
  -Hostname "app.pueblaride.mx" `
  -VpsIp "203.0.113.10" `
  -SshUser "root" `
  -IdentityFile "$HOME\.ssh\puebla_ride_vps"
```

También puedes probar:

```powershell
Invoke-RestMethod "https://app.pueblaride.mx/api/health"
Start-Process "https://app.pueblaride.mx"
Start-Process "https://app.pueblaride.mx/docs"
```

## 6. Comandos remotos útiles desde PowerShell

Estado Docker:

```powershell
ssh -i "$HOME\.ssh\puebla_ride_vps" root@IP_DEL_VPS "cd /opt/puebla_ride && docker compose --env-file .env.prod -f docker-compose.prod.yml ps"
```

Logs:

```powershell
ssh -i "$HOME\.ssh\puebla_ride_vps" root@IP_DEL_VPS "cd /opt/puebla_ride && docker compose --env-file .env.prod -f docker-compose.prod.yml logs --tail=150"
```

Logs backend:

```powershell
ssh -i "$HOME\.ssh\puebla_ride_vps" root@IP_DEL_VPS "cd /opt/puebla_ride && docker compose --env-file .env.prod -f docker-compose.prod.yml logs --tail=150 backend"
```

Reiniciar aplicación:

```powershell
ssh -i "$HOME\.ssh\puebla_ride_vps" root@IP_DEL_VPS "cd /opt/puebla_ride && docker compose --env-file .env.prod -f docker-compose.prod.yml restart backend frontend caddy"
```

## 7. Actualizaciones futuras

Vuelve a ejecutar `DEPLOY_FROM_WINDOWS.ps1` con los mismos parámetros. El instalador conserva:

- `.env.prod`
- volumen PostgreSQL/PostGIS
- volumen de documentos de chofer
- claves VAPID

No ejecuta `docker compose down -v`.

## 8. Límites del piloto de mapas

El despliegue automático usa como valores iniciales el demo público de OSRM y Nominatim público. Son apropiados sólo para validación/piloto de bajo volumen y no deben considerarse infraestructura comercial con SLA. La búsqueda de direcciones v3.6 es explícita (botón/Enter), no autocompletado, y cachea respuestas en Redis. Antes de cobrar a usuarios conviene migrar routing/geocoding a servicios propios o proveedores con SLA.
