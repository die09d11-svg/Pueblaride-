# Puebla Ride v3.7.2

Aplicación full-stack tipo Uber/DiDi enfocada en Puebla capital, municipios y recorridos intermunicipales. Esta etapa convierte el prototipo web en una **PWA instalable** y añade funciones operativas necesarias para una prueba de campo controlada: direcciones, viajes programados, pagos manuales, comisión, seguridad, chat, calificaciones, expediente documental y despliegue HTTPS.

> **Alcance real:** es una plataforma funcional para desarrollo, demostración y piloto controlado. Antes de transportar pasajeros de forma comercial deben resolverse regulación, seguros, privacidad, contratos, soporte 24/7, pagos reales, infraestructura con SLA y revisión profesional de seguridad.

## Seguimiento y geolocalización v3.7.2

- La ubicación automática del cliente es sólo una **candidata** hasta que la confirme; antes de confirmar no se publica al backend.
- En escritorio se requieren varias lecturas coherentes y se advierte que Windows/navegador puede estimar por Wi-Fi o red.
- Durante un viaje se descartan saltos incoherentes con el punto de recogida, la posición del chofer o una velocidad físicamente plausible.
- El mapa del cliente muestra un **automóvil animado** para el chofer, actualizado por WebSocket, con precisión y coordenadas reportadas.
- El mapa mantiene visible al chofer mientras se desplaza y el ETA se recalcula periódicamente por ruta.
- Las posiciones de chofer con precisión peor a ±200 m no sustituyen la última posición fiable ni se transmiten al cliente.

## Corrección de geolocalización v3.7.1

- Se eliminaron las coordenadas ficticias usadas como fallback en Puebla capital.
- Si el navegador no entrega una ubicación válida, la app **no inventa ni publica una ubicación**; pide ajustar el origen manualmente.
- El cliente sólo acepta lecturas recientes con precisión reportada de hasta 500 m y espera hasta 20 s por una lectura de ±150 m o mejor antes de confirmar automáticamente.
- El mapa muestra el radio de precisión GPS alrededor del marcador.
- Los choferes no pueden ponerse en línea sin una posición reciente y precisión de ±200 m o mejor.
- PostgreSQL guarda `accuracy_m` y el matching excluye ubicaciones antiguas o imprecisas.
- Las ubicaciones demo antiguas exactas de Puebla se eliminan automáticamente al arrancar y los choferes demo quedan offline hasta recibir GPS real.


## Novedades de v3.7

### Seguimiento real del chofer
- El cliente recibe cada posición GPS del chofer por WebSocket y el marcador se mueve sin recargar la pantalla.
- El seguimiento funciona mientras el chofer va por el cliente y durante `IN_PROGRESS`.
- Nuevo endpoint `GET /api/rides/{id}/live` con la posición más reciente de cliente/chofer, distancia al punto de recogida, ruta activa y ETAs.
- La ruta visible cambia dinámicamente: chofer → recogida antes de abordar y chofer → destino durante el viaje.

### Confirmación del punto de recogida
- Se eliminó el botón **Mi ubicación en Maps**.
- Al obtener GPS, la app pregunta **“¿Esta es la ubicación correcta para recogerte?”**.
- El cliente puede confirmar ese punto o elegir **No, ajustar en mapa**.
- El origen no se considera válido hasta que el cliente lo confirma o lo selecciona manualmente.
- La posición real del cliente continúa actualizándose por GPS sin mover silenciosamente el punto de recogida ya confirmado.

### ETA dinámico
- Mientras el chofer va por el cliente se recalcula su ETA al punto de recogida usando la posición actual del chofer y el motor de ruteo configurado.
- Se muestra una hora estimada de llegada del chofer y una hora estimada de llegada al destino.
- Durante el viaje el ETA a destino se vuelve a calcular desde la posición actual del chofer.
- La app muestra si el cliente se alejó del punto de recogida confirmado.
- Los timestamps de seguimiento usan UTC explícito y se presentan en la hora local del dispositivo.

### Exclusión inmediata al aceptar
- El bloqueo SQL existente sigue impidiendo que dos choferes tomen el mismo viaje.
- Al aceptarse/asignarse un viaje, el backend emite `ride_taken` por WebSocket a los demás choferes conectados para retirarlo inmediatamente de sus listas.
- El cliente recibe una notificación persistente con **nombre del chofer, vehículo, placa y calificación**.

## Novedades de v3.6

### Despliegue público desde Windows
- Nuevo `DEPLOY_FROM_WINDOWS.ps1` para publicar desde PowerShell.
- Configura el registro A de Cloudflare mediante API sin guardar el token en disco.
- Instala Docker Engine/Compose en un VPS Ubuntu 24.04 mediante SSH.
- Configura UFW para SSH/80/443.
- Genera secretos PostgreSQL/JWT directamente en el VPS.
- Genera y conserva las claves VAPID de Web Push.
- Levanta el `docker-compose.prod.yml`, espera HTTPS de Caddy y después activa Cloudflare Proxy.
- Configura Cloudflare en `Full (strict)`, `Always Use HTTPS` y WebSockets.
- Incluye verificación post-despliegue y comandos remotos de diagnóstico.
- Guía completa: `deployment/README_DEPLOY_WINDOWS.md`.

### Geocodificación apta para piloto público
- La búsqueda de direcciones deja de consultar en cada pulsación y ahora requiere **Buscar** o Enter.
- Las respuestas de geocodificación se cachean en Redis durante 24 horas.
- `ROUTING_URL` y `GEOCODING_URL` continúan siendo configurables para migrar a un proveedor con SLA o infraestructura propia.
- Los servicios públicos de Nominatim/OSRM deben considerarse únicamente una base para piloto de bajo volumen, no infraestructura comercial garantizada.

## Novedades de v3.5

### Llegada automática y navegación
- Nuevo estado `DRIVER_ARRIVED`.
- El GPS del chofer activa automáticamente la llegada al entrar en una geocerca configurable (70 m por defecto).
- Se rechaza la activación automática si la precisión GPS reportada es peor al umbral configurable (120 m por defecto).
- Botón manual **Llegué** como respaldo.
- El viaje no puede iniciarse hasta registrar la llegada.
- Botones para abrir la ubicación/navegación en Google Maps, Waze y OpenStreetMap.

### Centro de notificaciones
- Historial persistente en PostgreSQL.
- Contador de no leídas y marcado individual/global.
- Eventos para asignación, llegada, inicio, finalización, cancelación, chat, SOS, documentos y pagos.
- Notificación del dispositivo mientras la PWA está conectada.
- Web Push real preparado mediante VAPID; queda desactivado hasta configurar las claves del servidor.

### Arranque más robusto
- FastAPI reintenta la inicialización de PostgreSQL/PostGIS para sobrevivir al reinicio interno que puede ocurrir durante la primera creación del contenedor.
- Migración automática desde una base v3 existente: añade `DRIVER_ARRIVED`, `arrived_at` y las nuevas tablas de notificaciones sin requerir borrar el volumen.

## Funciones heredadas de v3

### Aplicación instalable
- PWA con `manifest.webmanifest` y Service Worker.
- Instalable desde Chrome/Edge/Android y compatible con “Añadir a pantalla de inicio” en navegadores compatibles.
- Diseño responsive para cliente, chofer y administración.
- En producción se sirve por HTTPS mediante Caddy.

### Cliente
- Búsqueda textual de origen/destino mediante geocodificación configurable.
- Selección alternativa directamente en el mapa.
- GPS del dispositivo.
- Viaje inmediato o **viaje programado**.
- Hasta 5 viajes programados pendientes por cliente.
- Número de pasajeros y notas al chofer.
- Efectivo o transferencia manual; tarjeta queda bloqueada hasta configurar un proveedor real.
- Tarifa local/intermunicipal y multiplicador de demanda moderado.
- Seguimiento del chofer.
- Chat cliente ↔ chofer.
- Compartir viaje mediante enlace público limitado.
- Contactos de confianza.
- SOS interno con GPS y registro de auditoría.
- Historial, estado de pago y calificación posterior.

### Chofer
- Registro de vehículo, placa y licencia.
- Expediente documental: identificación, licencia, tarjeta de circulación, seguro y fotografía.
- Un chofer nuevo **no puede ponerse en línea hasta estar verificado**.
- GPS continuo y recepción automática de solicitudes.
- Chat y llamada mediante enlace `tel:` del dispositivo.
- Inicio/finalización/cancelación.
- Confirmación de cobros manuales.
- Desglose de comisión y neto del chofer.
- Historial y calificación del cliente.

### Administración
- Métricas generales.
- Viajes activos, programados y completados.
- Alertas SOS abiertas/atendidas/resueltas.
- Verificación manual de choferes.
- Revisión documental individual.
- Descarga autenticada de documentos.
- Editor de tarifas por zona.
- Estado de pagos y viajes.

### Backend
- FastAPI + JWT HS256.
- PostgreSQL 16 + PostGIS 3.5 para consultas de proximidad.
- Redis 8 Pub/Sub para distribuir eventos WebSocket entre instancias.
- WebSockets autenticados.
- Bloqueos SQL para evitar doble asignación.
- Despachador periódico de viajes programados.
- Ruteo OSRM configurable con fallback geográfico.
- Geocodificación Nominatim configurable.
- PBKDF2-HMAC-SHA256 para contraseñas.
- Archivos de chofer fuera del frontend y accesibles sólo por administración autenticada.

## Arquitectura

```text
                         TELÉFONO
                 ┌─────────────────────┐
                 │ Puebla Ride PWA     │
                 │ Cliente / Chofer    │
                 └─────────┬───────────┘
                           │ HTTPS / WSS
                           ▼
                  ┌───────────────────┐
                  │ Caddy (producción)│
                  │ TLS automático    │
                  └─────────┬─────────┘
                            ▼
                  ┌───────────────────┐
                  │ Nginx + React     │
                  └──────┬───────┬────┘
                         │ /api  │ /ws
                         ▼       ▼
                    ┌────────────────┐
                    │ FastAPI        │
                    │ matching       │
                    │ pricing        │
                    │ scheduling     │
                    │ seguridad      │
                    └───────┬────────┘
                            │
          ┌─────────────────┼─────────────────┐
          ▼                 ▼                 ▼
   ┌──────────────┐  ┌────────────┐   ┌─────────────┐
   │PostgreSQL +  │  │ Redis      │   │ OSRM /      │
   │PostGIS       │  │ Pub/Sub    │   │ geocodificador│
   └──────────────┘  └────────────┘   └─────────────┘
```

## ¿Docker sigue siendo buena opción?

**Sí, para el servidor.** El cliente final no instala Docker: instala/abre la PWA. Docker encapsula FastAPI, PostgreSQL, Nginx y el proxy HTTPS, por lo que el entorno de desarrollo y el de un VPS se mantienen reproducibles.

Para un primer piloto, un único servidor Linux con Docker Compose es una arquitectura razonable. V3 ya incorpora Redis Pub/Sub para que las notificaciones WebSocket no dependan de una sola instancia y PostGIS para que la búsqueda del chofer cercano se ejecute en SQL. Al crecer, conviene mover PostgreSQL/PostGIS y documentos a servicios administrados/compartidos, separar el scheduler y dimensionar las réplicas según métricas reales.

**PWA vs. app nativa:** esta PWA sirve para instalar y probar el producto en teléfonos sin mantener dos apps todavía. Para una operación comercial tipo Uber/DiDi, donde el chofer debe reportar GPS y recibir eventos de forma fiable aun con la pantalla bloqueada o la app en segundo plano, la siguiente evolución recomendable es un cliente móvil nativo/cross-platform (por ejemplo React Native o Flutter). El backend, PostgreSQL/PostGIS, Redis y Docker se conservan; sólo cambia la capa móvil.

## Arranque local

Requisito: Docker Desktop en Windows/macOS o Docker Engine + Compose en Linux.

```powershell
docker compose up --build -d
```

En Windows también:

```powershell
.\START_WINDOWS.ps1
```

Abrir:

```text
http://localhost:8080
```

Swagger:

```text
http://localhost:8080/docs
```

## Cuentas demo

Cliente:

```text
cliente@demo.mx
Demo1234
```

Chofer Puebla:

```text
chofer@demo.mx
Demo1234
```

Chofer provincia:

```text
chofer2@demo.mx
Demo1234
```

Administrador:

```text
admin@demo.mx
Admin1234
```

## Prueba funcional sugerida

1. Inicia sesión como chofer en un teléfono/perfil de navegador y permite GPS.
2. Inicia sesión como cliente en otro dispositivo/perfil.
3. Busca una dirección o selecciona puntos en el mapa.
4. Solicita un viaje inmediato.
5. El chofer verificado más cercano se asigna automáticamente.
6. Prueba el chat desde ambos lados.
7. Desde Seguridad, genera una alerta SOS de prueba y revisa Administración → Alertas.
8. Comparte el enlace del viaje en una ventana privada: debe mostrar seguimiento limitado sin exponer teléfonos.
9. El chofer inicia y finaliza el viaje.
10. El chofer confirma el pago manual desde Historial.
11. Cliente y chofer pueden calificarse.
12. Programa otro viaje con al menos una hora de anticipación y comprueba Programados.

## Viajes programados

Un viaje con hora futura queda en `SCHEDULED`. El backend revisa periódicamente los viajes y los libera al despacho `SCHEDULED_DISPATCH_LEAD_MINUTES` minutos antes.

```text
SCHEDULED
   │
   │ ventana de despacho
   ▼
REQUESTED
   │
   ├── asignación automática ──► ACCEPTED
   │
   └── espera chofer
```

La programación está preparada para el piloto en una instancia de FastAPI. Los bloqueos de base reducen carreras, pero antes de operar con varias réplicas debe extraerse el scheduler a un worker/cola único para simplificar la operación distribuida.

## Pagos

V3 implementa el ciclo contable y operativo:

- `CASH`: efectivo.
- `TRANSFER`: transferencia confirmada manualmente.
- `CARD`: definido en el modelo, pero deshabilitado por defecto.
- `payment_records`: registro del cobro.
- `payment_status`: `PENDING`, `PAID`, `FAILED`, `REFUNDED`.
- comisión de plataforma configurable.

Al finalizar:

```text
platform_fee = final_fare × PLATFORM_COMMISSION_RATE
driver_payout = final_fare - platform_fee
```

No se almacenan números de tarjeta. Para tarjetas reales debe integrarse un PSP (por ejemplo uno disponible para la empresa) usando tokenización/checkout alojado y webhooks; nunca deben guardarse PAN/CVV en esta aplicación.

## Seguridad y SOS

El botón SOS:

- registra usuario, viaje, hora y ubicación disponible;
- crea un evento de auditoría;
- envía evento WebSocket a la contraparte y administradores conectados;
- aparece en el panel administrativo.

**No llama automáticamente a emergencias ni garantiza respuesta externa.** Esa integración requiere telefonía/proveedor y procedimientos operativos formales.

## Documentos del chofer

Tipos incluidos:

```text
INE
LICENSE
VEHICLE_CARD
INSURANCE
PHOTO
```

Formatos permitidos: PDF, JPG, PNG y WEBP. Límite predeterminado: 8 MB.

Cuando un chofer sube/reemplaza INE, licencia o tarjeta de circulación, su verificación se revoca hasta nueva revisión. El archivo no se expone mediante una URL pública; el administrador lo descarga desde un endpoint autenticado.

En producción seria conviene reemplazar el volumen local por almacenamiento de objetos privado con cifrado, retención y URLs temporales.

## Mapas, ruteo y geocodificación

Desarrollo:

```env
ROUTING_URL=https://router.project-osrm.org
GEOCODING_URL=https://nominatim.openstreetmap.org
```

Los endpoints públicos de demostración **no son infraestructura comercial con SLA**. Para un despliegue real usa un servicio contratado o una instancia propia respetando licencias, políticas de uso y atribución.

## Zonas precargadas

Puebla, Cholula, Atlixco, Tehuacán, Teziutlán, Huauchinango, Zacatlán, Izúcar de Matamoros, San Martín Texmelucan, Acatlán de Osorio y Tepexi de Rodríguez.

Son zonas operativas radiales configurables; no polígonos municipales oficiales.

En PostgreSQL, el matching automático usa PostGIS (`ST_DWithin`/`ST_Distance`) y un índice GiST sobre la ubicación del chofer. Las pruebas con SQLite conservan Haversine como fallback portable.

## Producción en un VPS con dominio y HTTPS

1. Compra/configura un dominio y apunta un registro A/AAAA al servidor.
2. Instala Docker Engine y Docker Compose.
3. Copia el repositorio al servidor.
4. Crea `.env.prod` a partir de `.env.prod.example`.
5. Usa secretos fuertes y `DEMO_DATA=false` (ya fijado en el compose de producción).
6. Ejecuta:

```bash
docker compose --env-file .env.prod -f docker-compose.prod.yml up --build -d
```

Caddy publica 80/443 y administra TLS; PostgreSQL/PostGIS, Redis, FastAPI y Nginx permanecen en la red interna de Docker.

Consulta `PRODUCTION_DEPLOY.md` para el procedimiento detallado.

## Variables principales

```env
POSTGRES_DB=puebla_ride
POSTGRES_USER=puebla_ride
POSTGRES_PASSWORD=...
SECRET_KEY=...
DEMO_DATA=true
APP_PORT=8080
CORS_ORIGINS=http://localhost,http://127.0.0.1
ROUTING_URL=https://router.project-osrm.org
GEOCODING_URL=https://nominatim.openstreetmap.org
REDIS_URL=redis://redis:6379/0
AUTO_ASSIGN_RADIUS_KM=35
INTERCITY_PER_KM_MXN=12.5
INTERCITY_MINIMUM_FARE_MXN=90
SCHEDULED_DISPATCH_LEAD_MINUTES=20
PLATFORM_COMMISSION_RATE=0.12
PAYMENTS_MODE=manual
CARD_PAYMENTS_ENABLED=false
```

## Persistencia v3.7

V3.7 conserva los volúmenes usados desde v3:

```text
postgres_data_v3
driver_uploads_v3
```

Las actualizaciones v3 → v3.5 → v3.6 → v3.7 conservan la base y aplican las migraciones ligeras al arrancar. Para conservar usuarios, viajes y expedientes **no uses `docker compose down -v`**. Un borrado con `-v` sólo debe hacerse si deliberadamente quieres reiniciar todos los datos de una instalación de pruebas.

## Endpoints de etapa 3 / 3.5 / 3.6 / 3.7

```text
GET    /api/geocode/search?q=...
GET    /api/payments/config
GET    /api/emergency-contacts
POST   /api/emergency-contacts
DELETE /api/emergency-contacts/{id}
POST   /api/rides/{id}/sos
GET    /api/rides/{id}/messages
POST   /api/rides/{id}/messages
POST   /api/rides/{id}/rating
GET    /api/rides/scheduled
GET    /api/rides/{id}/live
POST   /api/rides/{id}/payment/confirm
GET    /api/driver/documents
POST   /api/driver/documents/{type}
GET    /api/admin/documents
GET    /api/admin/documents/{id}/file
PUT    /api/admin/documents/{id}
GET    /api/admin/emergencies
PUT    /api/admin/emergencies/{id}
GET    /api/public/rides/share/{token}
POST   /api/rides/{id}/arrive
GET    /api/notifications
GET    /api/notifications/config
PUT    /api/notifications/{id}/read
POST   /api/notifications/read-all
POST   /api/notifications/push-subscription
DELETE /api/notifications/push-subscription
```

Los endpoints de v1/v2 permanecen disponibles.

## Validaciones realizadas en esta entrega

- compilación de sintaxis Python;
- 7 pruebas unitarias, incluidas geocerca y ETA dinámico;
- prueba integral con base temporal:
  - autenticación;
  - viaje programado;
  - viaje inmediato y asignación;
  - chat;
  - SOS;
  - inicio/finalización;
  - comisión y neto;
  - confirmación de pago;
  - calificación;
  - seguimiento público;
  - subida y revisión documental;
  - KPIs administrativos;
  - cancelación de viaje programado;
  - llegada automática por GPS con filtro de precisión;
  - persistencia/lectura de notificaciones y marcado como leído;
  - transición `DRIVER_ARRIVED` → `IN_PROGRESS`;
- sintaxis JSX/JavaScript comprobada con TypeScript `tsc`;
- YAML y JSON validados;
- WebSocket cliente/chofer validado con actualización GPS;
- evento `ride_taken` validado: el viaje desaparece de otros choferes al aceptarse;
- integración v3.7 validada: asignación → identidad del chofer → ETA → movimiento GPS → notificación persistente;
- configuración Redis/PostGIS revisada estáticamente.

El entorno de construcción de esta entrega no dispone del motor Docker y no permitió descargar dependencias NPM, por lo que **no se afirma** que el `docker compose up --build` haya sido ejecutado aquí. Esa es la prueba final a realizar en una máquina con Docker/Internet.

## Antes de una operación pública real

Prioridades restantes:

1. proveedor real de pagos y conciliación;
2. OSRM/Valhalla/geocoder con SLA o autohospedado;
3. recuperación de cuenta y endurecimiento del canal Push;
4. almacenamiento privado de documentos en objeto/S3 compatible;
5. backups externos y restauración probada;
6. logs, métricas y alertas;
7. rate limiting, WAF y pruebas de seguridad;
8. scheduler externo al escalar API (Redis Pub/Sub ya está incluido);
9. migraciones Alembic en lugar de depender de `create_all`;
10. políticas de privacidad, términos, seguros y revisión regulatoria/fiscal aplicable;
11. centro de soporte y protocolo de incidentes;
12. publicación nativa en Play Store/App Store si se desea distribución de tienda.

## Git

La etapa 3.7 debe aparecer como un sexto commit sobre los anteriores. Consulta:

```bash
git log --oneline --decorate
```


## Activar Web Push

El centro de notificaciones funciona sin claves VAPID mientras la PWA mantenga conexión WebSocket. Para recibir avisos Push con la aplicación cerrada/hibernada, genera un par VAPID desde el contenedor:

```powershell
docker compose build backend
docker compose run --rm --user root backend python -m app.vapid_keys
```

El comando crea `secrets/vapid_private.pem` y `secrets/vapid_public.txt` y muestra tres variables. Copia los valores a un archivo `.env` (local) o `.env.prod` (servidor):

```env
VAPID_PRIVATE_KEY=/app/secrets/vapid_private.pem
VAPID_PUBLIC_KEY=PEGA_AQUI_LA_CLAVE_PUBLICA
VAPID_SUBJECT=mailto:admin@tudominio.mx
```

Después reconstruye/reinicia el backend. En producción Web Push requiere HTTPS, que ya está contemplado mediante Caddy.

## Flujo de llegada

```text
ACCEPTED
   │
   │ GPS del chofer dentro de 70 m + precisión aceptable
   │      o botón manual «Llegué»
   ▼
DRIVER_ARRIVED
   │
   ├─ guarda arrived_at
   ├─ crea evento de auditoría
   ├─ notifica al cliente
   └─ habilita «Cliente a bordo · iniciar viaje»
          │
          ▼
     IN_PROGRESS
```
