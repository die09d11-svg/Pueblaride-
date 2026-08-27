#!/usr/bin/env sh
set -eu
mkdir -p backups
STAMP=$(date +%Y%m%d_%H%M%S)
docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-puebla_ride}" "${POSTGRES_DB:-puebla_ride}" > "backups/puebla_ride_${STAMP}.sql"
echo "Backup creado: backups/puebla_ride_${STAMP}.sql"
