#!/usr/bin/env bash
set -Eeuo pipefail

DOMAIN="${1:?Falta DOMAIN}"
ROOT_DOMAIN="${2:?Falta ROOT_DOMAIN}"
SSH_PORT="${3:-22}"
ARCHIVE="${4:-/tmp/puebla_ride_deploy.tar.gz}"
APP_DIR="/opt/puebla_ride"
ENV_FILE="$APP_DIR/.env.prod"
COMPOSE_FILE="$APP_DIR/docker-compose.prod.yml"

log() { printf '\n[Puebla Ride] %s\n' "$*"; }
fail() { printf '\n[ERROR] %s\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || fail "Este script debe ejecutarse como root/sudo."
[[ -f "$ARCHIVE" ]] || fail "No se encontró el paquete $ARCHIVE"

log "Preparando Ubuntu y utilidades"
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y ca-certificates curl gnupg git ufw openssl tar

if ! command -v docker >/dev/null 2>&1; then
  log "Instalando Docker Engine desde el repositorio oficial"
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  cat >/etc/apt/sources.list.d/docker.sources <<DOCKER_REPO
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
DOCKER_REPO
  apt-get update
  apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi

systemctl enable --now docker

docker --version
docker compose version

log "Configurando firewall del servidor"
ufw allow "${SSH_PORT}/tcp" >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null
ufw status

log "Instalando/actualizando archivos de la aplicación"
STAGING="$(mktemp -d)"
ENV_BACKUP="$(mktemp)"
SECRETS_BACKUP="$(mktemp -d)"
cleanup() { rm -rf "$STAGING" "$ENV_BACKUP" "$SECRETS_BACKUP"; }
trap cleanup EXIT

tar -xzf "$ARCHIVE" -C "$STAGING"

if [[ -f "$APP_DIR/.env.prod" ]]; then
  cp "$APP_DIR/.env.prod" "$ENV_BACKUP"
fi
if [[ -d "$APP_DIR/secrets" ]]; then
  cp -a "$APP_DIR/secrets/." "$SECRETS_BACKUP/" || true
fi

mkdir -p "$APP_DIR"
find "$APP_DIR" -mindepth 1 -maxdepth 1 -exec rm -rf {} +
cp -a "$STAGING/." "$APP_DIR/"
mkdir -p "$APP_DIR/secrets"

if [[ -s "$ENV_BACKUP" ]]; then
  cp "$ENV_BACKUP" "$ENV_FILE"
fi
if [[ -n "$(find "$SECRETS_BACKUP" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]]; then
  cp -a "$SECRETS_BACKUP/." "$APP_DIR/secrets/"
fi

cd "$APP_DIR"

set_env() {
  local key="$1" value="$2"
  touch "$ENV_FILE"
  sed -i "/^${key}=/d" "$ENV_FILE"
  printf '%s=%s\n' "$key" "$value" >> "$ENV_FILE"
}

if [[ ! -f "$ENV_FILE" ]]; then
  log "Creando .env.prod y secretos de infraestructura"
  touch "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  set_env DOMAIN "$DOMAIN"
  set_env POSTGRES_DB "puebla_ride"
  set_env POSTGRES_USER "puebla_ride"
  set_env POSTGRES_PASSWORD "$(openssl rand -hex 32)"
  set_env SECRET_KEY "$(openssl rand -hex 64)"
  set_env REDIS_URL "redis://redis:6379/0"
  set_env ROUTING_URL "https://router.project-osrm.org"
  set_env GEOCODING_URL "https://nominatim.openstreetmap.org"
  set_env GEOCODING_USER_AGENT "PueblaRide/3.6-contacto@${ROOT_DOMAIN}"
  set_env AUTO_ASSIGN_RADIUS_KM "35"
  set_env INTERCITY_PER_KM_MXN "12.5"
  set_env INTERCITY_MINIMUM_FARE_MXN "90"
  set_env SCHEDULED_DISPATCH_LEAD_MINUTES "20"
  set_env PLATFORM_COMMISSION_RATE "0.12"
  set_env PAYMENTS_MODE "manual"
  set_env CARD_PAYMENTS_ENABLED "false"
  set_env DRIVER_ARRIVAL_RADIUS_M "70"
  set_env DRIVER_ARRIVAL_MAX_ACCURACY_M "120"
  set_env DATABASE_STARTUP_RETRIES "60"
  set_env DATABASE_STARTUP_RETRY_SECONDS "2"
else
  log "Conservando .env.prod existente y actualizando dominio"
  set_env DOMAIN "$DOMAIN"
fi

chmod 600 "$ENV_FILE"
chmod 700 "$APP_DIR/secrets"

log "Descargando imágenes base"
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" pull postgres redis caddy

log "Construyendo backend para preparar Web Push"
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" build backend

if [[ ! -f "$APP_DIR/secrets/vapid_private.pem" || ! -f "$APP_DIR/secrets/vapid_public.txt" ]]; then
  log "Generando claves VAPID para notificaciones Push"
  docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" run --rm --no-deps --user root \
    -e VAPID_OUTPUT_DIR=/app/secrets backend python -m app.vapid_keys
fi

if [[ -f "$APP_DIR/secrets/vapid_public.txt" ]]; then
  VAPID_PUBLIC_KEY="$(tr -d '\r\n' < "$APP_DIR/secrets/vapid_public.txt")"
  set_env VAPID_PRIVATE_KEY "/app/secrets/vapid_private.pem"
  set_env VAPID_PUBLIC_KEY "$VAPID_PUBLIC_KEY"
  set_env VAPID_SUBJECT "mailto:admin@${ROOT_DOMAIN}"
fi
chmod 600 "$ENV_FILE"
# El backend corre como UID 10001. Conservamos la clave privada fuera de Git,
# legible sólo por ese usuario y root.
chown -R 10001:10001 "$APP_DIR/secrets"
chmod 750 "$APP_DIR/secrets"
[[ -f "$APP_DIR/secrets/vapid_private.pem" ]] && chmod 640 "$APP_DIR/secrets/vapid_private.pem"
[[ -f "$APP_DIR/secrets/vapid_public.txt" ]] && chmod 644 "$APP_DIR/secrets/vapid_public.txt"

log "Construyendo y levantando Puebla Ride"
docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" up --build -d

log "Esperando servicios Docker saludables"
for _ in $(seq 1 90); do
  unhealthy="$(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" ps --format json 2>/dev/null | grep -E '"Health":"(unhealthy|starting)"|"State":"(exited|restarting|dead)"' || true)"
  backend_health="$(docker inspect --format='{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" ps -q backend)" 2>/dev/null || true)"
  postgres_health="$(docker inspect --format='{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" ps -q postgres)" 2>/dev/null || true)"
  redis_health="$(docker inspect --format='{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" ps -q redis)" 2>/dev/null || true)"
  if [[ "$backend_health" == "healthy" && "$postgres_health" == "healthy" && "$redis_health" == "healthy" && -z "$unhealthy" ]]; then
    break
  fi
  sleep 2
done

docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" ps

backend_health="$(docker inspect --format='{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$(docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" ps -q backend)" 2>/dev/null || true)"
[[ "$backend_health" == "healthy" ]] || {
  docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" logs --tail=120 backend postgres
  fail "Backend no quedó saludable."
}

log "Esperando certificado HTTPS de Caddy"
https_ok=0
for _ in $(seq 1 90); do
  if curl -fsS --resolve "${DOMAIN}:443:127.0.0.1" "https://${DOMAIN}/api/health" >/tmp/puebla_ride_health.json 2>/dev/null; then
    https_ok=1
    break
  fi
  sleep 2
done

if [[ "$https_ok" -ne 1 ]]; then
  docker compose --env-file "$ENV_FILE" -f "$COMPOSE_FILE" logs --tail=160 caddy
  fail "Caddy no pudo completar HTTPS. Verifica que ${DOMAIN} apunte a este VPS y que 80/443 estén accesibles también en el firewall del proveedor."
fi

log "HTTPS del origen verificado"
cat /tmp/puebla_ride_health.json || true
printf '\nPUEBLA_RIDE_ORIGIN_READY=https://%s\n' "$DOMAIN"
