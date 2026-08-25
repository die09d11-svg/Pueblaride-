#!/usr/bin/env sh
set -eu
docker compose up --build -d
echo "Puebla Ride: http://localhost:8080"
docker compose ps
