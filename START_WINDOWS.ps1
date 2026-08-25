$ErrorActionPreference = "Stop"
Write-Host "== Puebla Ride ==" -ForegroundColor Cyan

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "Docker no está disponible. Instala Docker Desktop y vuelve a ejecutar este archivo." -ForegroundColor Red
    exit 1
}

Write-Host "Construyendo y arrancando servicios..." -ForegroundColor Yellow
docker compose up --build -d

Write-Host "Esperando servicios..." -ForegroundColor Yellow
Start-Sleep -Seconds 5
docker compose ps

Write-Host "Abriendo http://localhost:8080" -ForegroundColor Green
Start-Process "http://localhost:8080"
