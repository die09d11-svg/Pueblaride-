# Despliegue de Puebla Ride v3.5 en un servidor Linux

## Arquitectura recomendada para el primer piloto

- 1 VPS Linux con Docker Engine + Compose.
- Caddy como entrada HTTPS.
- Frontend Nginx/React dentro de Docker.
- FastAPI dentro de Docker.
- PostgreSQL + PostGIS dentro de Docker para piloto; para mayor criticidad, migrar a PostgreSQL/PostGIS administrado.
- Redis dentro de Docker para Pub/Sub de eventos en tiempo real.
- OSRM y geocodificación mediante proveedor con SLA o instancias separadas.
- Backups fuera del mismo servidor.

## DNS

Crea un registro DNS para `ride.tudominio.mx` apuntando a la IP pública del VPS. Espera a que el dominio resuelva antes de iniciar Caddy.

## Firewall

Expón únicamente:

```text
22/tcp   SSH (idealmente limitado por IP/VPN)
80/tcp   HTTP para validación/redirección TLS
443/tcp  HTTPS
```

No publiques 5432, 6379 ni 8000.

## Preparar variables

```bash
cp .env.prod.example .env.prod
nano .env.prod
```

Genera secretos, por ejemplo:

```bash
openssl rand -hex 32
openssl rand -base64 48
```

No reutilices credenciales demo.

## Arrancar

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml pull
docker compose --env-file .env.prod -f docker-compose.prod.yml up --build -d
docker compose --env-file .env.prod -f docker-compose.prod.yml ps
```

## Logs

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml logs -f --tail=200
```

## Actualizar

```bash
git pull
docker compose --env-file .env.prod -f docker-compose.prod.yml up --build -d
```

## Backup inicial de PostgreSQL

```bash
mkdir -p backups
docker compose --env-file .env.prod -f docker-compose.prod.yml exec -T postgres \
  pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" | gzip > "backups/puebla_ride_$(date +%F_%H%M).sql.gz"
```

No consideres que existe un sistema de backups hasta haber probado también una restauración en otra base.

## PWA

Una vez que `https://ride.tudominio.mx` cargue correctamente, el navegador móvil podrá ofrecer instalación. La PWA necesita HTTPS en producción para Service Worker y varias capacidades del dispositivo.

## Escalamiento

No añadas Kubernetes de inicio. Primero mide CPU, memoria, latencia, conexiones WebSocket y carga de PostgreSQL. Si necesitas más de una instancia de FastAPI:

1. extrae el scheduler a un worker único;
2. conserva Redis Pub/Sub (ya incluido) y considera Redis administrado/HA;
3. usa almacenamiento externo compartido para documentos;
4. migra PostgreSQL/PostGIS a servicio administrado o HA;
5. coloca balanceo delante de las réplicas.


## Notificaciones Web Push

Antes de abrir el piloto al público, genera VAPID una sola vez y conserva la clave privada fuera de Git:

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml build backend
docker compose --env-file .env.prod -f docker-compose.prod.yml run --rm --user root backend python -m app.vapid_keys
```

Copia a `.env.prod` la clave pública mostrada y configura:

```env
VAPID_PRIVATE_KEY=/app/secrets/vapid_private.pem
VAPID_PUBLIC_KEY=...
VAPID_SUBJECT=mailto:admin@tudominio.mx
DRIVER_ARRIVAL_RADIUS_M=70
DRIVER_ARRIVAL_MAX_ACCURACY_M=120
```

El directorio `secrets/` está excluido de Git. Haz una copia segura de la clave privada: si la pierdes o la rotas, los dispositivos deberán volver a suscribirse.

## Actualizar una instalación v3 existente

No borres el volumen de PostgreSQL. Desde el directorio actualizado:

```bash
docker compose down
docker compose up --build -d
docker compose ps
```

El backend reintenta la conexión durante la inicialización de PostGIS y aplica las migraciones ligeras de v3 → v3.5 al arrancar. **No uses `docker compose down -v`** durante la actualización, porque `-v` elimina los volúmenes de datos.
