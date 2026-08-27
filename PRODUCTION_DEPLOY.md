# Despliegue de Puebla Ride v3.7

La ruta recomendada es **PWA pública → Cloudflare → Caddy/HTTPS → Docker Compose en Ubuntu → FastAPI/PostgreSQL/PostGIS/Redis**.

Para Windows, utiliza la guía y automatización:

```text
deployment/README_DEPLOY_WINDOWS.md
deployment/Deploy-PueblaRide.ps1
deployment/Prepare-SSH-Key.ps1
deployment/Check-Production.ps1
```

## Comando principal

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\DEPLOY_FROM_WINDOWS.ps1 `
  -RootDomain "pueblaride.mx" `
  -Hostname "app.pueblaride.mx" `
  -VpsIp "IP_PUBLICA_DEL_VPS" `
  -SshUser "root" `
  -IdentityFile "$HOME\.ssh\puebla_ride_vps"
```

El script hace DNS Cloudflare, SCP/SSH, instalación Docker, secretos, VAPID, Docker Compose, Caddy, HTTPS y activación final del proxy Cloudflare.

## Arquitectura pública

```text
Teléfono / PWA
      |
      | HTTPS + WSS
      v
Cloudflare Proxy
      |
      v
Caddy :80/:443
      |
      v
Frontend Nginx
      |
      +---- /api -> FastAPI
      +---- /ws  -> FastAPI WebSocket
                       |
                       +-- PostgreSQL + PostGIS
                       +-- Redis
                       +-- routing/geocoding configurables
```

Sólo 80/443 (y SSH administrativo) deben estar expuestos al exterior. PostgreSQL 5432, Redis 6379 y FastAPI 8000 no se publican en `docker-compose.prod.yml`.

## Actualización

Vuelve a ejecutar el script PowerShell con los mismos parámetros. Los datos están en volúmenes Docker y los secretos/VAPID se conservan. No uses `docker compose down -v` salvo que realmente quieras destruir los datos.

## Routing/geocoding

Los endpoints públicos de OSRM/Nominatim son sólo un valor inicial de piloto. Para uso comercial sostenido configura `ROUTING_URL` y `GEOCODING_URL` hacia servicios propios o proveedores con SLA. v3.7 elimina el autocompletado por pulsación y usa búsqueda explícita con caché Redis para reducir consultas.
