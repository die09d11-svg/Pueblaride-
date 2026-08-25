# Puebla Ride v2

Aplicación full-stack de transporte privado tipo Uber/DiDi enfocada en Puebla capital y operación intermunicipal/provincial. Esta segunda etapa agrega ruteo vial, asignación automática, WebSockets, telemetría SQL, tarifas por zona, historial visible y centro administrativo.

## Qué incluye esta versión

### Cliente
- Registro e inicio de sesión JWT.
- Mapa OpenStreetMap + Leaflet.
- Ubicación GPS y selección manual de origen/destino.
- Ruta por calles mediante OSRM cuando está disponible.
- Respaldo automático Haversine si OSRM no responde.
- Distancia y tiempo estimados.
- Tarifas locales e intermunicipales.
- Asignación automática del chofer libre más cercano.
- Seguimiento de la ubicación del chofer por WebSocket.
- Cancelación antes de iniciar.
- Historial de viajes en la interfaz.

### Chofer
- Registro con vehículo, placa y licencia.
- Estado conectado/desconectado.
- GPS con `watchPosition`.
- Asignación automática de solicitudes cercanas.
- Bandeja manual para solicitudes que hayan quedado sin asignación.
- Datos del cliente, ruta vial y tarifa.
- Iniciar/finalizar/cancelar viaje.
- Historial de viajes.
- Indicador de verificación administrativa y calificación base.

### Administración
- Cuenta ADMIN separada.
- KPIs: usuarios, choferes, conectados, viajes activos/completados y reservas brutas.
- Lista de choferes y verificación/revocación.
- Lista de viajes recientes.
- Editor de tarifas y radio de operación por zona.

### Backend / SQL
- FastAPI.
- PostgreSQL 16.
- JWT.
- WebSocket autenticado.
- `location_pings` para telemetría del viaje.
- `ride_events` para auditoría operacional.
- índices parciales únicos para impedir dos viajes activos simultáneos por cliente/chofer.
- asignación con bloqueo de filas (`SELECT ... FOR UPDATE`).

## Zonas precargadas

Las zonas de v2 son **zonas operativas configurables alrededor de cabeceras**, no límites municipales oficiales. Se incluyen Puebla, Cholula, Atlixco, Tehuacán, Teziutlán, Huauchinango, Zacatlán, Izúcar de Matamoros, San Martín Texmelucan, Acatlán de Osorio y Tepexi de Rodríguez.

El administrador puede cambiar radio y tarifas desde la propia aplicación.

## Ejecutar en Windows, macOS o Linux

Requisito: Docker Desktop (o Docker Engine + Compose).

Desde la carpeta raíz:

```powershell
docker compose up --build
```

En Windows también puedes ejecutar:

```powershell
.\START_WINDOWS.ps1
```

Abrir:

```text
http://localhost:8080
```

## Cuentas demo

Cliente:

```text
cliente@demo.mx
Demo1234
```

Chofer 1:

```text
chofer@demo.mx
Demo1234
```

Chofer 2:

```text
chofer2@demo.mx
Demo1234
```

Administrador:

```text
admin@demo.mx
Admin1234
```

## Prueba completa recomendada

1. Abre una sesión como chofer y permite ubicación.
2. Déjalo **En línea**.
3. Abre otra ventana/perfil de navegador como cliente.
4. Selecciona origen y destino.
5. Espera la estimación: debe mostrar km, minutos, zona, tipo de tarifa y si la ruta proviene de OSRM o del respaldo.
6. Solicita el viaje.
7. Si existe un chofer libre dentro de `AUTO_ASSIGN_RADIUS_KM`, quedará asignado automáticamente.
8. Mueve uno de los dispositivos: la contraparte recibe eventos WebSocket y refresca la posición.
9. El chofer inicia y finaliza.
10. Ambos perfiles muestran el viaje en Historial y el administrador lo ve en su panel.

## Arquitectura

```text
                 ┌──────────────────────┐
                 │ Browser / PWA future │
                 └──────────┬───────────┘
                            │ HTTP + WS
                            ▼
                 ┌──────────────────────┐
                 │ Nginx + React/Vite   │
                 └──────────┬───────────┘
                            │ /api /ws
                            ▼
                 ┌──────────────────────┐
                 │ FastAPI              │
                 │ matching / pricing   │
                 │ routing / realtime   │
                 └───────┬──────┬───────┘
                         │      │
                         │      └────────────► OSRM configurable
                         ▼
                 ┌──────────────────────┐
                 │ PostgreSQL 16        │
                 └──────────────────────┘
```

## Ruteo

Por defecto:

```env
ROUTING_URL=https://router.project-osrm.org
```

Ese servidor público es útil para desarrollo y demostración, pero **no debe considerarse infraestructura comercial con SLA**. La aplicación tiene fallback si falla. Para producción se debe apuntar `ROUTING_URL` a un OSRM/Valhalla propio o a un proveedor con contrato.

## Tarifas

Dentro de una misma zona:

```text
max(tarifa_mínima, banderazo + distancia_km × precio_por_km)
```

Entre zonas distintas o fuera de una zona:

```text
max(mínimo_intermunicipal, recargo + distancia_km × precio_intermunicipal_km)
```

Los valores de cada zona se almacenan en PostgreSQL y se editan desde Administración.

## Variables importantes

```env
POSTGRES_DB=puebla_ride
POSTGRES_USER=puebla_ride
POSTGRES_PASSWORD=...
SECRET_KEY=...
DEMO_DATA=true
APP_PORT=8080
CORS_ORIGINS=http://localhost,http://127.0.0.1
ROUTING_URL=https://router.project-osrm.org
ROUTING_TIMEOUT_SECONDS=5
AUTO_ASSIGN_RADIUS_KM=35
INTERCITY_PER_KM_MXN=12.5
INTERCITY_MINIMUM_FARE_MXN=90
```

## Docker y actualización desde v1

V2 usa el volumen `postgres_data_v2` para no arrancar accidentalmente sobre el esquema de la etapa 1. Esto hace que el ZIP sea reproducible incluso si ya probaste la versión anterior en la misma computadora.

Para reiniciar completamente v2:

```powershell
docker compose down -v
docker compose up --build
```

## Endpoints principales

```text
POST /api/auth/register
POST /api/auth/login
GET  /api/auth/me
PUT  /api/location
PUT  /api/driver/online
GET  /api/drivers/nearby
GET  /api/service-areas
POST /api/rides/estimate
POST /api/rides
GET  /api/rides/current
GET  /api/rides/history
GET  /api/rides/available
POST /api/rides/{id}/accept
POST /api/rides/{id}/start
POST /api/rides/{id}/complete
POST /api/rides/{id}/cancel
GET  /api/admin/summary
GET  /api/admin/users
GET  /api/admin/rides
PUT  /api/admin/drivers/{id}/verify
PUT  /api/admin/service-areas/{id}
WS   /ws?token=<JWT>
```

Swagger:

```text
http://localhost:8080/docs
```

## Qué sigue antes de operación comercial real

Esta versión ya cubre el núcleo técnico de despacho, pero no debe ponerse a cobrar viajes reales sin una fase adicional de producción. Los siguientes bloques son prioritarios:

- pagos y liquidación a choferes;
- comisión de plataforma;
- cálculo de tarifa real con peajes/tiempo/demanda;
- geocodificación por texto y búsqueda de direcciones;
- verificación documental real;
- SOS, compartir viaje y contactos de confianza;
- notificaciones push;
- calificaciones mutuas;
- recuperación de cuenta y MFA para administración;
- Redis/pub-sub si se replica FastAPI en varios servidores;
- migraciones Alembic;
- almacenamiento de documentos en objeto/S3;
- observabilidad, backups y alertas;
- HTTPS y secretos gestionados;
- pruebas de carga y revisión de seguridad;
- análisis jurídico, fiscal, privacidad y regulación aplicable.

## Producción recomendada

Mantener Docker es conveniente. Para la primera publicación real conviene separar:

```text
VPS/containers: Nginx + FastAPI
PostgreSQL: servicio administrado o servidor privado
Routing: OSRM/Valhalla propio
TLS: dominio + HTTPS
Backups: automáticos y externos
```

No expongas PostgreSQL a Internet y cambia todas las credenciales de `.env` antes de desplegar.
