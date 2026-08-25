# Puebla Ride

MVP full-stack de transporte privado tipo Uber/DiDi, orientado a Puebla capital y zonas provinciales. Incluye dos áreas de usuario: **cliente** y **chofer**.

## Funciones incluidas

- Registro e inicio de sesión con JWT.
- Roles CLIENT y DRIVER.
- Registro de vehículo, placa y licencia para choferes.
- Geolocalización del navegador.
- Mapa con OpenStreetMap + Leaflet, sin Google Maps API.
- Cliente: seleccionar origen/destino, obtener estimación, solicitar y cancelar viaje.
- Cliente: ver choferes conectados cercanos.
- Chofer: conectarse/desconectarse, publicar ubicación y ver solicitudes.
- Aceptar, iniciar, finalizar o cancelar viajes.
- Persistencia PostgreSQL.
- Prevención básica de doble aceptación mediante bloqueo de fila en PostgreSQL.
- Historial de viajes disponible por API.
- Datos demo automáticos para probar en dos navegadores.
- Docker Compose para ejecutar frontend, backend y PostgreSQL con un solo comando.

## Ejecución rápida

### Requisitos

1. Windows 10/11, macOS o Linux.
2. Docker Desktop con Docker Compose.

### Arrancar

Desde la carpeta raíz:

```powershell
docker compose up --build
```

Abrir:

```text
http://localhost:8080
```

### Cuentas de prueba

Cliente:

```text
cliente@demo.mx
Demo1234
```

Chofer:

```text
chofer@demo.mx
Demo1234
```

Para probar el flujo completo, abre un navegador normal con el cliente y una ventana de incógnito con el chofer.

## Flujo de prueba

1. Entra como chofer, deja el estado **En línea** y permite la ubicación.
2. Entra como cliente.
3. Usa tu ubicación o selecciona un origen en el mapa.
4. Selecciona **Elegir destino** y haz clic en el mapa.
5. Solicita el viaje.
6. El chofer verá la solicitud en pocos segundos.
7. El chofer acepta el viaje.
8. El cliente verá los datos del chofer.
9. El chofer pulsa **Iniciar viaje** y después **Finalizar viaje**.
10. El viaje se almacena en PostgreSQL.

## Arquitectura

```text
Navegador
   |
   v
Nginx (frontend React)
   | /api
   v
FastAPI
   |
   v
PostgreSQL
```

El frontend se publica con Nginx y el mismo Nginx hace reverse proxy hacia FastAPI. Esto evita tener que exponer directamente PostgreSQL o el backend al usuario final.

## Decisión Docker vs. despliegue directo

Para desarrollo y entrega reproducible, Docker es la opción preferida: fija versiones, encapsula PostgreSQL y permite arrancar el sistema completo con un comando.

Para producción, Docker también es recomendable, pero debe ejecutarse en una VPS o plataforma de contenedores con HTTPS, copias de seguridad y variables secretas reales. No se recomienda desplegar PostgreSQL directamente a Internet.

## Limitaciones deliberadas del MVP

Este repositorio es funcional para validar el producto y el flujo operacional, pero no debe usarse todavía como plataforma comercial real sin completar aspectos de producción:

- verificación documental y de identidad del chofer;
- cumplimiento regulatorio y fiscal aplicable;
- pagos reales;
- motor de ruteo vial real;
- cálculo dinámico de tarifas;
- push notifications;
- historial/telemetría GPS de alta frecuencia;
- centro de soporte y emergencias;
- sistema antifraude;
- calificaciones;
- auditoría y observabilidad;
- alta disponibilidad y backups;
- pruebas de carga y seguridad.

La distancia del MVP usa Haversine con un factor de corrección de 1.22 para aproximar distancia vial. Para producción conviene integrar o autoalojar OSRM, Valhalla u otro motor de ruteo.

## Comandos útiles

Ver estado:

```powershell
docker compose ps
```

Ver logs:

```powershell
docker compose logs -f
```

Detener:

```powershell
docker compose down
```

Eliminar también la base local:

```powershell
docker compose down -v
```

Reconstruir desde cero:

```powershell
docker compose build --no-cache
docker compose up
```

## API

FastAPI expone, entre otros:

- `POST /api/auth/register`
- `POST /api/auth/login`
- `GET /api/auth/me`
- `PUT /api/location`
- `PUT /api/driver/online`
- `GET /api/drivers/nearby`
- `POST /api/rides/estimate`
- `POST /api/rides`
- `GET /api/rides/current`
- `GET /api/rides/history`
- `GET /api/rides/available`
- `POST /api/rides/{id}/accept`
- `POST /api/rides/{id}/start`
- `POST /api/rides/{id}/complete`
- `POST /api/rides/{id}/cancel`

## Seguridad antes de producción

Cambia como mínimo `SECRET_KEY` y `POSTGRES_PASSWORD`, desactiva `DEMO_DATA`, configura HTTPS y restringe `CORS_ORIGINS` al dominio real.
