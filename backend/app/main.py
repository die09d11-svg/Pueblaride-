import asyncio
import json
import logging
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from .config import settings
from .db import Base, SessionLocal, engine, get_db
from .deps import get_current_user, require_role
from .models import (
    DriverProfile,
    EmergencyEvent,
    EmergencyStatus,
    LocationPing,
    PaymentMethod,
    PaymentRecord,
    PaymentStatus,
    Ride,
    RideEvent,
    RideStatus,
    ServiceArea,
    User,
    UserLocation,
    UserRole,
)
from .presenters import driver_summary, ride_to_dict
from .pricing import calculate_fare
from .realtime import manager
from .notification_service import notify_user
from .notifications_api import router as notifications_router
from .routing import get_route
from .schemas import (
    AdminSummary,
    AdminUserRow,
    LocationUpdate,
    LoginRequest,
    MessageResponse,
    NearbyDriver,
    OnlineUpdate,
    RegisterRequest,
    RideCreate,
    RideEstimateRequest,
    RideEstimateResponse,
    RideOut,
    RideLiveOut,
    ServiceAreaOut,
    ServiceAreaUpdate,
    TokenResponse,
    UserOut,
    VerifyDriverRequest,
)
from .security import create_access_token, decode_access_token, hash_password, verify_password
from .seed import sanitize_legacy_demo_locations, seed_demo_data, seed_reference_data
from .services import haversine_km, is_location_operational, should_mark_driver_arrived
from .spatial import nearby_verified_driver_distances
from .stage3 import router as stage3_router
from .tracking import build_live_tracking


logger = logging.getLogger("puebla_ride")

ACTIVE_STATUSES = [RideStatus.REQUESTED, RideStatus.ACCEPTED, RideStatus.DRIVER_ARRIVED, RideStatus.IN_PROGRESS]
DRIVER_BUSY_STATUSES = [RideStatus.ACCEPTED, RideStatus.DRIVER_ARRIVED, RideStatus.IN_PROGRESS]


def ride_options():
    return (
        joinedload(Ride.client).joinedload(User.location),
        joinedload(Ride.driver).joinedload(User.location),
        joinedload(Ride.driver).joinedload(User.driver_profile),
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    # El primer arranque de la imagen PostGIS puede aceptar conexiones y luego
    # reiniciar mientras instala extensiones. Reintentamos toda la preparación
    # de la base para que FastAPI no muera por esa ventana de inicialización.
    last_error = None
    for attempt in range(1, settings.database_startup_retries + 1):
        try:
            if engine.dialect.name == "postgresql":
                with engine.begin() as connection:
                    connection.execute(text("CREATE EXTENSION IF NOT EXISTS postgis"))

            Base.metadata.create_all(bind=engine)

            if engine.dialect.name == "postgresql":
                # Migraciones ligeras compatibles con instalaciones v3 ya existentes.
                with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
                    connection.execute(text("ALTER TYPE ride_status ADD VALUE IF NOT EXISTS 'DRIVER_ARRIVED'"))
                with engine.begin() as connection:
                    connection.execute(text("ALTER TABLE rides ADD COLUMN IF NOT EXISTS arrived_at TIMESTAMP"))
                    connection.execute(text("ALTER TABLE user_locations ADD COLUMN IF NOT EXISTS accuracy_m DOUBLE PRECISION"))
                    connection.execute(text("DROP INDEX IF EXISTS uq_active_driver_ride"))
                    connection.execute(text("DROP INDEX IF EXISTS uq_active_client_ride"))
                    connection.execute(text(
                        """
                        CREATE UNIQUE INDEX IF NOT EXISTS uq_active_driver_ride
                        ON rides (driver_id)
                        WHERE driver_id IS NOT NULL AND status IN ('ACCEPTED','DRIVER_ARRIVED','IN_PROGRESS')
                        """
                    ))
                    connection.execute(text(
                        """
                        CREATE UNIQUE INDEX IF NOT EXISTS uq_active_client_ride
                        ON rides (client_id)
                        WHERE status IN ('REQUESTED','ACCEPTED','DRIVER_ARRIVED','IN_PROGRESS')
                        """
                    ))
                    connection.execute(text(
                        """
                        CREATE INDEX IF NOT EXISTS ix_user_locations_geography
                        ON user_locations USING GIST
                        ((ST_SetSRID(ST_MakePoint(lng, lat), 4326)::geography))
                        """
                    ))
            last_error = None
            break
        except SQLAlchemyError as exc:
            last_error = exc
            logger.warning(
                "Base de datos aún no estable (intento %s/%s): %s",
                attempt, settings.database_startup_retries, exc,
            )
            await asyncio.sleep(settings.database_startup_retry_seconds)
    if last_error is not None:
        raise last_error

    db = SessionLocal()
    try:
        seed_reference_data(db)
        if settings.demo_data:
            seed_demo_data(db)
            sanitize_legacy_demo_locations(db)
    finally:
        db.close()

    await manager.start()
    worker = asyncio.create_task(scheduled_dispatch_loop())
    try:
        yield
    finally:
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass
        await manager.stop()


app = FastAPI(title=settings.app_name, version="3.8.1", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(stage3_router)
app.include_router(notifications_router)


def get_ride_or_404(db: Session, ride_id: int) -> Ride:
    ride = db.scalar(select(Ride).where(Ride.id == ride_id).options(*ride_options()))
    if ride is None:
        raise HTTPException(status_code=404, detail="Viaje no encontrado")
    return ride


def active_ride_query(user: User):
    if user.role == UserRole.CLIENT:
        return and_(Ride.client_id == user.id, Ride.status.in_(ACTIVE_STATUSES))
    if user.role == UserRole.DRIVER:
        return and_(Ride.driver_id == user.id, Ride.status.in_(DRIVER_BUSY_STATUSES))
    return Ride.id == -1


def add_event(db: Session, ride_id: int, event_type: str, actor_id: int | None = None, detail: str | None = None):
    db.add(RideEvent(ride_id=ride_id, actor_id=actor_id, event_type=event_type, detail=detail))


def driver_has_active_ride(db: Session, driver_id: int) -> bool:
    return db.scalar(
        select(Ride.id).where(Ride.driver_id == driver_id, Ride.status.in_(DRIVER_BUSY_STATUSES)).limit(1)
    ) is not None


def auto_assign_ride(db: Session, ride: Ride) -> User | None:
    # En PostgreSQL/PostGIS el filtrado geográfico se hace dentro de SQL. En
    # SQLite/pruebas se conserva el cálculo Haversine como fallback portable.
    spatial_candidates = nearby_verified_driver_distances(
        db, ride.origin_lat, ride.origin_lng, settings.auto_assign_radius_km,
        max_age_seconds=settings.driver_location_max_age_seconds,
        max_accuracy_m=settings.driver_online_max_accuracy_m,
    )
    if spatial_candidates is not None:
        candidates = [(distance, driver_id) for driver_id, distance in spatial_candidates]
    else:
        drivers = db.scalars(
            select(User)
            .where(User.role == UserRole.DRIVER, User.is_online.is_(True))
            .options(joinedload(User.location), joinedload(User.driver_profile))
        ).unique().all()
        candidates = []
        for driver in drivers:
            if not driver.location or not driver.driver_profile or not driver.driver_profile.is_verified:
                continue
            if not is_location_operational(
                driver.location.updated_at, driver.location.accuracy_m,
                max_age_seconds=settings.driver_location_max_age_seconds,
                max_accuracy_m=settings.driver_online_max_accuracy_m,
            ):
                continue
            distance = haversine_km(ride.origin_lat, ride.origin_lng, driver.location.lat, driver.location.lng)
            if distance <= settings.auto_assign_radius_km:
                candidates.append((distance, driver.id))

    for distance, driver_id in sorted(candidates):
        locked_driver = db.scalar(select(User).where(User.id == driver_id).with_for_update())
        if locked_driver is None or not locked_driver.is_online or driver_has_active_ride(db, driver_id):
            continue
        ride.driver_id = driver_id
        ride.status = RideStatus.ACCEPTED
        ride.accepted_at = datetime.utcnow()
        ride.assigned_by = "AUTO"
        add_event(db, ride.id, "AUTO_ASSIGNED", driver_id, f"Chofer a {distance:.2f} km del origen")
        return locked_driver
    return None


def auto_assign_pending_to_driver(db: Session, driver: User) -> Ride | None:
    if not driver.location or not driver.driver_profile or not driver.driver_profile.is_verified or driver_has_active_ride(db, driver.id):
        return None
    if not is_location_operational(
        driver.location.updated_at, driver.location.accuracy_m,
        max_age_seconds=settings.driver_location_max_age_seconds,
        max_accuracy_m=settings.driver_online_max_accuracy_m,
    ):
        return None
    pending = db.scalars(
        select(Ride).where(Ride.status == RideStatus.REQUESTED).order_by(Ride.created_at.asc()).limit(100)
    ).all()
    candidates = []
    for ride in pending:
        distance = haversine_km(driver.location.lat, driver.location.lng, ride.origin_lat, ride.origin_lng)
        if distance <= settings.auto_assign_radius_km:
            candidates.append((distance, ride.id))
    for distance, ride_id in sorted(candidates):
        ride = db.scalar(select(Ride).where(Ride.id == ride_id).with_for_update())
        if ride is None or ride.status != RideStatus.REQUESTED or driver_has_active_ride(db, driver.id):
            continue
        ride.driver_id = driver.id
        ride.status = RideStatus.ACCEPTED
        ride.accepted_at = datetime.utcnow()
        ride.assigned_by = "AUTO"
        add_event(db, ride.id, "AUTO_ASSIGNED", driver.id, f"Asignado al ponerse en línea; {distance:.2f} km")
        return ride
    return None


async def broadcast_ride_taken(ride_id: int, assigned_driver_id: int | None):
    """Retira una solicitud aceptada de las pantallas de otros choferes en tiempo real."""
    db = SessionLocal()
    try:
        driver_ids = db.scalars(
            select(User.id).where(
                User.role == UserRole.DRIVER,
                User.is_online.is_(True),
                User.id != assigned_driver_id if assigned_driver_id is not None else User.id > 0,
            )
        ).all()
    finally:
        db.close()
    payload = {"type": "ride_taken", "ride_id": ride_id, "assigned_driver_id": assigned_driver_id}
    for driver_id in driver_ids:
        await manager.send_user(driver_id, payload)


def queue_ride_notifications(background_tasks: BackgroundTasks, ride: Ride):
    background_tasks.add_task(manager.send_user, ride.client_id, {"type": "ride_update", "ride_id": ride.id, "status": ride.status.value})
    if ride.driver_id:
        background_tasks.add_task(manager.send_user, ride.driver_id, {"type": "ride_update", "ride_id": ride.id, "status": ride.status.value})

    if ride.status == RideStatus.SCHEDULED:
        background_tasks.add_task(notify_user, ride.client_id, "Viaje programado", "Tu viaje quedó reservado correctamente.", "RIDE_SCHEDULED", ride_id=ride.id)
    elif ride.status == RideStatus.REQUESTED:
        background_tasks.add_task(notify_user, ride.client_id, "Buscando chofer", "Estamos buscando un chofer disponible cerca de tu origen.", "RIDE_REQUESTED", ride_id=ride.id)
    elif ride.status == RideStatus.ACCEPTED:
        driver = driver_summary(ride.driver) if ride.driver else None
        if driver:
            detail = f"{driver['name']} va por ti en {driver.get('vehicle') or 'su vehículo'}, placa {driver.get('plate') or 'por confirmar'}."
            if driver.get('rating') is not None:
                detail += f" Calificación {driver['rating']:.1f}."
        else:
            detail = "Tu chofer va en camino al punto de recogida."
        background_tasks.add_task(
            notify_user, ride.client_id, "Ya tienes chofer", detail, "DRIVER_ASSIGNED",
            ride_id=ride.id, data={"driver": driver} if driver else None,
        )
        if ride.driver_id:
            background_tasks.add_task(notify_user, ride.driver_id, "Nuevo viaje asignado", f"Dirígete al punto de recogida del viaje #{ride.id}.", "RIDE_ASSIGNED", ride_id=ride.id)
            background_tasks.add_task(broadcast_ride_taken, ride.id, ride.driver_id)
    elif ride.status == RideStatus.DRIVER_ARRIVED:
        background_tasks.add_task(notify_user, ride.client_id, "Tu chofer llegó", "El chofer ya se encuentra en el punto de recogida.", "DRIVER_ARRIVED", ride_id=ride.id)
        if ride.driver_id:
            background_tasks.add_task(notify_user, ride.driver_id, "Llegada registrada", "Se notificó al cliente que ya llegaste.", "ARRIVAL_CONFIRMED", ride_id=ride.id)
    elif ride.status == RideStatus.IN_PROGRESS:
        background_tasks.add_task(notify_user, ride.client_id, "Viaje iniciado", "Tu viaje ya está en curso.", "RIDE_STARTED", ride_id=ride.id)
        if ride.driver_id:
            background_tasks.add_task(notify_user, ride.driver_id, "Viaje iniciado", "Navega hacia el destino del cliente.", "RIDE_STARTED", ride_id=ride.id)
    elif ride.status == RideStatus.COMPLETED:
        background_tasks.add_task(notify_user, ride.client_id, "Viaje finalizado", "El viaje terminó. Ya puedes calificar al chofer.", "RIDE_COMPLETED", ride_id=ride.id)
        if ride.driver_id:
            background_tasks.add_task(notify_user, ride.driver_id, "Viaje finalizado", "El viaje terminó y quedó registrado en tu historial.", "RIDE_COMPLETED", ride_id=ride.id)
    elif ride.status == RideStatus.CANCELLED:
        background_tasks.add_task(notify_user, ride.client_id, "Viaje cancelado", f"El viaje #{ride.id} fue cancelado.", "RIDE_CANCELLED", ride_id=ride.id)
        if ride.driver_id:
            background_tasks.add_task(notify_user, ride.driver_id, "Viaje cancelado", f"El viaje #{ride.id} fue cancelado.", "RIDE_CANCELLED", ride_id=ride.id)


def normalize_scheduled_time(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def current_surge_multiplier(db: Session) -> float:
    online = db.scalar(
        select(func.count()).select_from(User).where(User.role == UserRole.DRIVER, User.is_online.is_(True))
    ) or 0
    waiting = db.scalar(
        select(func.count()).select_from(Ride).where(Ride.status == RideStatus.REQUESTED)
    ) or 0
    pressure = (waiting + 1) / max(online, 1)
    if pressure >= 4:
        return 1.35
    if pressure >= 3:
        return 1.25
    if pressure >= 2:
        return 1.15
    return 1.0


def dispatch_due_scheduled_rides(db: Session) -> list[Ride]:
    cutoff = datetime.utcnow() + timedelta(minutes=settings.scheduled_dispatch_lead_minutes)
    query = select(Ride).where(
        Ride.status == RideStatus.SCHEDULED,
        Ride.scheduled_for.is_not(None),
        Ride.scheduled_for <= cutoff,
    ).order_by(Ride.scheduled_for.asc()).limit(50)
    if db.bind and db.bind.dialect.name == "postgresql":
        query = query.with_for_update(skip_locked=True)
    due = db.scalars(query).all()
    dispatched: list[Ride] = []
    for ride in due:
        client_busy = db.scalar(
            select(Ride.id).where(
                Ride.client_id == ride.client_id,
                Ride.id != ride.id,
                Ride.status.in_(ACTIVE_STATUSES),
            ).limit(1)
        )
        if client_busy:
            continue
        ride.status = RideStatus.REQUESTED
        add_event(db, ride.id, "SCHEDULED_DISPATCHED", ride.client_id, "Viaje programado liberado a despacho")
        auto_assign_ride(db, ride)
        dispatched.append(ride)
    if dispatched:
        db.commit()
    return dispatched


async def scheduled_dispatch_loop():
    while True:
        await asyncio.sleep(max(settings.scheduled_worker_seconds, 10))
        db = SessionLocal()
        try:
            rides = dispatch_due_scheduled_rides(db)
            for ride in rides:
                await manager.send_user(ride.client_id, {"type": "ride_update", "ride_id": ride.id, "status": ride.status.value})
                await notify_user(
                    ride.client_id, "Tu viaje programado se acerca",
                    "La reserva entró a despacho y estamos asignando un chofer.",
                    "SCHEDULED_DISPATCH", ride_id=ride.id,
                )
                if ride.driver_id:
                    await manager.send_user(ride.driver_id, {"type": "ride_update", "ride_id": ride.id, "status": ride.status.value})
                    await notify_user(
                        ride.driver_id, "Viaje programado asignado",
                        f"Tienes asignado el viaje #{ride.id}; dirígete al punto de recogida.",
                        "RIDE_ASSIGNED", ride_id=ride.id,
                    )
                    await broadcast_ride_taken(ride.id, ride.driver_id)
        except Exception:
            db.rollback()
            logger.exception("Error en el despachador de viajes programados")
        finally:
            db.close()


@app.get("/api/health")
def health():
    return {"status": "ok", "service": settings.app_name, "version": "3.8.1"}


@app.post("/api/auth/register", response_model=TokenResponse, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if payload.role == UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="No se permite registrar administradores desde la interfaz pública")
    if db.scalar(select(User).where(or_(User.email == payload.email, User.phone == payload.phone))):
        raise HTTPException(status_code=409, detail="El correo o teléfono ya está registrado")

    if payload.role == UserRole.DRIVER:
        required = [payload.vehicle_make, payload.vehicle_model, payload.vehicle_color, payload.vehicle_year, payload.plate, payload.license_number]
        if not all(required):
            raise HTTPException(status_code=422, detail="Un chofer debe registrar vehículo, placa y licencia")

    user = User(
        name=payload.name.strip(),
        email=payload.email,
        phone=payload.phone.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    try:
        db.flush()
        if payload.role == UserRole.DRIVER:
            user.driver_profile = DriverProfile(
                user_id=user.id,
                vehicle_make=payload.vehicle_make.strip(),
                vehicle_model=payload.vehicle_model.strip(),
                vehicle_color=payload.vehicle_color.strip(),
                vehicle_year=payload.vehicle_year,
                plate=payload.plate.strip().upper(),
                license_number=payload.license_number.strip().upper(),
            )
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Placa, licencia, correo o teléfono duplicado")

    return {"access_token": create_access_token(user.id), "user": user}


@app.post("/api/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(
        select(User).where(User.email == str(payload.email).lower()).options(joinedload(User.driver_profile))
    )
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")
    return {"access_token": create_access_token(user.id), "user": user}


@app.get("/api/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = Query(default="")):
    user_id = decode_access_token(token)
    if user_id is None:
        await websocket.close(code=4401)
        return
    db = SessionLocal()
    try:
        if db.get(User, user_id) is None:
            await websocket.close(code=4401)
            return
    finally:
        db.close()

    await manager.connect(user_id, websocket)
    try:
        await websocket.send_json({"type": "connected", "user_id": user_id})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(user_id, websocket)
    except Exception:
        manager.disconnect(user_id, websocket)


@app.put("/api/location", response_model=MessageResponse)
def update_location(
    payload: LocationUpdate,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == UserRole.DRIVER and (payload.accuracy_m is None or payload.accuracy_m > settings.driver_online_max_accuracy_m):
        # Una lectura imprecisa no debe reemplazar la última posición fiable del chofer
        # ni propagarse al mapa del cliente.
        return {"message": f"Lectura descartada: precisión mayor a ±{settings.driver_online_max_accuracy_m:.0f} m"}

    location = db.scalar(select(UserLocation).where(UserLocation.user_id == user.id))
    if location is None:
        location = UserLocation(user_id=user.id, lat=payload.lat, lng=payload.lng, accuracy_m=payload.accuracy_m)
        db.add(location)
    else:
        location.lat = payload.lat
        location.lng = payload.lng
        location.accuracy_m = payload.accuracy_m
        location.updated_at = datetime.utcnow()

    ride_query = select(Ride).where(active_ride_query(user)).order_by(Ride.created_at.desc())
    if user.role == UserRole.DRIVER:
        ride_query = ride_query.with_for_update()
    ride = db.scalar(ride_query)
    other_user_id = None
    auto_arrived = False
    distance_to_pickup_m = None
    if ride:
        db.add(LocationPing(ride_id=ride.id, user_id=user.id, lat=payload.lat, lng=payload.lng))
        other_user_id = ride.driver_id if user.role == UserRole.CLIENT else ride.client_id
        if user.role == UserRole.DRIVER and ride.status == RideStatus.ACCEPTED:
            distance_to_pickup_m = haversine_km(payload.lat, payload.lng, ride.origin_lat, ride.origin_lng) * 1000
            if should_mark_driver_arrived(
                distance_to_pickup_m, payload.accuracy_m,
                settings.driver_arrival_radius_m, settings.driver_arrival_max_accuracy_m,
            ):
                ride.status = RideStatus.DRIVER_ARRIVED
                ride.arrived_at = datetime.utcnow()
                add_event(
                    db, ride.id, "DRIVER_ARRIVED", user.id,
                    f"Llegada automática a {distance_to_pickup_m:.0f} m del origen"
                    + (f"; precisión GPS {payload.accuracy_m:.0f} m" if payload.accuracy_m is not None else ""),
                )
                auto_arrived = True
    db.commit()

    if other_user_id:
        background_tasks.add_task(
            manager.send_user,
            other_user_id,
            {
                "type": "location", "user_id": user.id, "ride_id": ride.id,
                "lat": payload.lat, "lng": payload.lng,
                "accuracy_m": payload.accuracy_m,
                "status": ride.status.value,
                "updated_at": datetime.utcnow().isoformat(),
                "distance_to_pickup_m": round(distance_to_pickup_m, 1) if distance_to_pickup_m is not None else None,
            },
        )
    if auto_arrived:
        result = get_ride_or_404(db, ride.id)
        queue_ride_notifications(background_tasks, result)
        return {"message": "Ubicación actualizada; llegada detectada automáticamente"}
    return {"message": "Ubicación actualizada"}


@app.put("/api/driver/online", response_model=MessageResponse)
def set_online(
    payload: OnlineUpdate,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_role(UserRole.DRIVER)),
    db: Session = Depends(get_db),
):
    if payload.is_online and (not user.driver_profile or not user.driver_profile.is_verified):
        raise HTTPException(status_code=403, detail="Tu expediente debe estar verificado antes de operar")
    if payload.is_online:
        if not user.location or not is_location_operational(
            user.location.updated_at, user.location.accuracy_m,
            max_age_seconds=settings.driver_location_max_age_seconds,
            max_accuracy_m=settings.driver_online_max_accuracy_m,
        ):
            raise HTTPException(
                status_code=409,
                detail=f"Necesitamos una ubicación GPS reciente con precisión de ±{settings.driver_online_max_accuracy_m:.0f} m o mejor antes de ponerte en línea",
            )
    user.is_online = payload.is_online
    assigned = None
    if payload.is_online:
        assigned = auto_assign_pending_to_driver(db, user)
    db.commit()
    if assigned:
        queue_ride_notifications(background_tasks, assigned)
    return {"message": "Estado actualizado"}


@app.get("/api/drivers/nearby", response_model=list[NearbyDriver])
def nearby_drivers(
    lat: float = Query(ge=-90, le=90),
    lng: float = Query(ge=-180, le=180),
    radius_km: float = Query(default=40, ge=1, le=150),
    _: User = Depends(require_role(UserRole.CLIENT)),
    db: Session = Depends(get_db),
):
    drivers = db.scalars(
        select(User)
        .where(User.role == UserRole.DRIVER, User.is_online.is_(True))
        .options(joinedload(User.location), joinedload(User.driver_profile))
    ).unique().all()

    result = []
    for driver in drivers:
        if not driver.location or driver_has_active_ride(db, driver.id):
            continue
        if not is_location_operational(
            driver.location.updated_at, driver.location.accuracy_m,
            max_age_seconds=settings.driver_location_max_age_seconds,
            max_accuracy_m=settings.driver_online_max_accuracy_m,
        ):
            continue
        distance = haversine_km(lat, lng, driver.location.lat, driver.location.lng)
        if distance <= radius_km:
            profile = driver.driver_profile
            result.append(
                {
                    "id": driver.id,
                    "name": driver.name,
                    "lat": driver.location.lat,
                    "lng": driver.location.lng,
                    "distance_km": round(distance, 2),
                    "vehicle": f"{profile.vehicle_make} {profile.vehicle_model}" if profile else None,
                    "is_verified": profile.is_verified if profile else False,
                    "rating": profile.rating if profile else 5.0,
                }
            )
    return sorted(result, key=lambda item: item["distance_km"])


@app.get("/api/service-areas", response_model=list[ServiceAreaOut])
def list_service_areas(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(select(ServiceArea).order_by(ServiceArea.name)).all()


@app.post("/api/rides/estimate", response_model=RideEstimateResponse)
def ride_estimate(payload: RideEstimateRequest, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    route = get_route(payload.origin_lat, payload.origin_lng, payload.destination_lat, payload.destination_lng)
    fare = calculate_fare(
        db,
        route.distance_km,
        payload.origin_lat,
        payload.origin_lng,
        payload.destination_lat,
        payload.destination_lng,
    )
    scheduled_for = normalize_scheduled_time(payload.scheduled_for)
    is_future_scheduled = bool(
        scheduled_for and scheduled_for > datetime.utcnow() + timedelta(minutes=settings.scheduled_dispatch_lead_minutes)
    )
    surge = 1.0 if is_future_scheduled else current_surge_multiplier(db)
    return {
        "distance_km": route.distance_km,
        "estimated_fare": round(fare.fare * surge, 2),
        "estimated_minutes": route.duration_minutes,
        "surge_multiplier": surge,
        "origin_zone": fare.origin_zone,
        "destination_zone": fare.destination_zone,
        "fare_type": fare.fare_type,
        "routing_source": route.source,
        "route_points": route.points,
    }


@app.post("/api/rides", response_model=RideOut, status_code=201)
def create_ride(
    payload: RideCreate,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_role(UserRole.CLIENT)),
    db: Session = Depends(get_db),
):
    scheduled_for = normalize_scheduled_time(payload.scheduled_for)
    dispatch_cutoff = datetime.utcnow() + timedelta(minutes=settings.scheduled_dispatch_lead_minutes)
    if scheduled_for and scheduled_for <= dispatch_cutoff:
        raise HTTPException(
            status_code=422,
            detail=f"Un viaje programado debe reservarse con al menos {settings.scheduled_dispatch_lead_minutes} minutos de anticipación",
        )
    is_future_scheduled = scheduled_for is not None

    if payload.payment_method == PaymentMethod.CARD and not settings.card_payments_enabled:
        raise HTTPException(status_code=409, detail="Pagos con tarjeta todavía no están configurados; usa efectivo o transferencia")

    if is_future_scheduled:
        future_count = db.scalar(
            select(func.count()).select_from(Ride).where(
                Ride.client_id == user.id,
                Ride.status == RideStatus.SCHEDULED,
            )
        ) or 0
        if future_count >= 5:
            raise HTTPException(status_code=409, detail="Máximo 5 viajes programados pendientes")
    elif db.scalar(select(Ride).where(active_ride_query(user))):
        raise HTTPException(status_code=409, detail="Ya tienes un viaje activo")

    route = get_route(payload.origin_lat, payload.origin_lng, payload.destination_lat, payload.destination_lng)
    fare = calculate_fare(
        db,
        route.distance_km,
        payload.origin_lat,
        payload.origin_lng,
        payload.destination_lat,
        payload.destination_lng,
    )
    surge = 1.0 if is_future_scheduled else current_surge_multiplier(db)
    estimated_fare = round(fare.fare * surge, 2)
    ride = Ride(
        client_id=user.id,
        origin_lat=payload.origin_lat,
        origin_lng=payload.origin_lng,
        origin_address=payload.origin_address,
        destination_lat=payload.destination_lat,
        destination_lng=payload.destination_lng,
        destination_address=payload.destination_address,
        status=RideStatus.SCHEDULED if is_future_scheduled else RideStatus.REQUESTED,
        distance_km=route.distance_km,
        estimated_minutes=route.duration_minutes,
        estimated_fare=estimated_fare,
        surge_multiplier=surge,
        origin_zone=fare.origin_zone,
        destination_zone=fare.destination_zone,
        fare_type=fare.fare_type,
        routing_source=route.source,
        route_geometry=json.dumps(route.points),
        payment_method=payload.payment_method,
        scheduled_for=scheduled_for,
        passenger_count=payload.passenger_count,
        trip_notes=payload.trip_notes,
        share_token=secrets.token_urlsafe(24),
    )
    db.add(ride)
    try:
        db.flush()
        if is_future_scheduled:
            add_event(db, ride.id, "SCHEDULED", user.id, f"Programado para {scheduled_for.isoformat()}")
        else:
            add_event(db, ride.id, "REQUESTED", user.id)
            auto_assign_ride(db, ride)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="No fue posible crear o asignar el viaje; intenta nuevamente")

    result = get_ride_or_404(db, ride.id)
    queue_ride_notifications(background_tasks, result)
    return ride_to_dict(result)


@app.get("/api/rides/current", response_model=RideOut | None)
def current_ride(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == UserRole.ADMIN:
        return None
    ride = db.scalar(
        select(Ride)
        .where(active_ride_query(user))
        .order_by(Ride.created_at.desc())
        .options(*ride_options())
    )
    return ride_to_dict(ride) if ride else None


@app.get("/api/rides/{ride_id}/live", response_model=RideLiveOut)
def live_ride_tracking(
    ride_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = get_ride_or_404(db, ride_id)
    if user.role == UserRole.CLIENT and ride.client_id != user.id:
        raise HTTPException(status_code=403, detail="Este viaje no te pertenece")
    if user.role == UserRole.DRIVER and ride.driver_id != user.id:
        raise HTTPException(status_code=403, detail="Este viaje no te pertenece")
    if user.role not in {UserRole.CLIENT, UserRole.DRIVER, UserRole.ADMIN}:
        raise HTTPException(status_code=403, detail="Sin acceso al seguimiento")
    return build_live_tracking(ride)


@app.get("/api/rides/history", response_model=list[RideOut])
def ride_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role == UserRole.ADMIN:
        condition = Ride.id > 0
    else:
        condition = Ride.client_id == user.id if user.role == UserRole.CLIENT else Ride.driver_id == user.id
    rides = db.scalars(
        select(Ride).where(condition).order_by(Ride.created_at.desc()).limit(50).options(*ride_options())
    ).unique().all()
    return [ride_to_dict(ride) for ride in rides]


@app.get("/api/rides/available", response_model=list[RideOut])
def available_rides(user: User = Depends(require_role(UserRole.DRIVER)), db: Session = Depends(get_db)):
    if not user.is_online or driver_has_active_ride(db, user.id):
        return []
    rides = db.scalars(
        select(Ride)
        .where(Ride.status == RideStatus.REQUESTED)
        .order_by(Ride.created_at.asc())
        .limit(30)
        .options(joinedload(Ride.client).joinedload(User.location))
    ).unique().all()
    return [ride_to_dict(ride) for ride in rides]


@app.post("/api/rides/{ride_id}/accept", response_model=RideOut)
def accept_ride(
    ride_id: int,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_role(UserRole.DRIVER)),
    db: Session = Depends(get_db),
):
    if not user.is_online:
        raise HTTPException(status_code=409, detail="Debes estar en línea para aceptar viajes")
    profile = db.scalar(select(DriverProfile).where(DriverProfile.user_id == user.id))
    if profile is None or not profile.is_verified:
        raise HTTPException(status_code=403, detail="Tu expediente debe estar verificado antes de aceptar viajes")

    db.scalar(select(User).where(User.id == user.id).with_for_update())
    if driver_has_active_ride(db, user.id):
        raise HTTPException(status_code=409, detail="Ya tienes un viaje activo")

    ride = db.scalar(select(Ride).where(Ride.id == ride_id).with_for_update())
    if ride is None:
        raise HTTPException(status_code=404, detail="Viaje no encontrado")
    if ride.status != RideStatus.REQUESTED:
        raise HTTPException(status_code=409, detail="Otro chofer ya tomó este viaje")

    ride.driver_id = user.id
    ride.status = RideStatus.ACCEPTED
    ride.accepted_at = datetime.utcnow()
    ride.assigned_by = "MANUAL"
    add_event(db, ride.id, "ACCEPTED", user.id, "Aceptación manual")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="El viaje o el chofer ya fue asignado")
    result = get_ride_or_404(db, ride.id)
    queue_ride_notifications(background_tasks, result)
    return ride_to_dict(result)


@app.post("/api/rides/{ride_id}/arrive", response_model=RideOut)
def mark_driver_arrived(
    ride_id: int,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_role(UserRole.DRIVER)),
    db: Session = Depends(get_db),
):
    ride = get_ride_or_404(db, ride_id)
    if ride.driver_id != user.id:
        raise HTTPException(status_code=403, detail="Este viaje no te pertenece")
    if ride.status == RideStatus.DRIVER_ARRIVED:
        return ride_to_dict(ride)
    if ride.status != RideStatus.ACCEPTED:
        raise HTTPException(status_code=409, detail="Sólo puedes marcar llegada cuando vas hacia el cliente")
    ride.status = RideStatus.DRIVER_ARRIVED
    ride.arrived_at = datetime.utcnow()
    detail = "Llegada confirmada manualmente"
    if user.location:
        distance_m = haversine_km(user.location.lat, user.location.lng, ride.origin_lat, ride.origin_lng) * 1000
        detail += f" a {distance_m:.0f} m del origen"
    add_event(db, ride.id, "DRIVER_ARRIVED", user.id, detail)
    db.commit()
    result = get_ride_or_404(db, ride.id)
    queue_ride_notifications(background_tasks, result)
    return ride_to_dict(result)


@app.post("/api/rides/{ride_id}/start", response_model=RideOut)
def start_ride(
    ride_id: int,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_role(UserRole.DRIVER)),
    db: Session = Depends(get_db),
):
    ride = get_ride_or_404(db, ride_id)
    if ride.driver_id != user.id:
        raise HTTPException(status_code=403, detail="Este viaje no te pertenece")
    if ride.status != RideStatus.DRIVER_ARRIVED:
        raise HTTPException(status_code=409, detail="Primero debes confirmar tu llegada al punto de recogida")
    ride.status = RideStatus.IN_PROGRESS
    ride.started_at = datetime.utcnow()
    add_event(db, ride.id, "STARTED", user.id)
    db.commit()
    result = get_ride_or_404(db, ride.id)
    queue_ride_notifications(background_tasks, result)
    return ride_to_dict(result)


@app.post("/api/rides/{ride_id}/complete", response_model=RideOut)
def complete_ride(
    ride_id: int,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_role(UserRole.DRIVER)),
    db: Session = Depends(get_db),
):
    ride = get_ride_or_404(db, ride_id)
    if ride.driver_id != user.id:
        raise HTTPException(status_code=403, detail="Este viaje no te pertenece")
    if ride.status != RideStatus.IN_PROGRESS:
        raise HTTPException(status_code=409, detail="El viaje debe estar en curso")
    ride.status = RideStatus.COMPLETED
    ride.completed_at = datetime.utcnow()
    ride.final_fare = ride.estimated_fare
    ride.platform_fee = round(ride.final_fare * settings.platform_commission_rate, 2)
    ride.driver_payout = round(ride.final_fare - ride.platform_fee, 2)
    add_event(db, ride.id, "COMPLETED", user.id)
    if db.scalar(select(PaymentRecord).where(PaymentRecord.ride_id == ride.id)) is None:
        db.add(
            PaymentRecord(
                ride_id=ride.id,
                method=ride.payment_method,
                status=PaymentStatus.PENDING,
                amount_mxn=ride.final_fare,
                provider="manual" if ride.payment_method != PaymentMethod.CARD else settings.payments_mode,
            )
        )
    db.commit()
    result = get_ride_or_404(db, ride.id)
    queue_ride_notifications(background_tasks, result)
    return ride_to_dict(result)


@app.post("/api/rides/{ride_id}/cancel", response_model=RideOut)
def cancel_ride(
    ride_id: int,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ride = get_ride_or_404(db, ride_id)
    if user.role == UserRole.CLIENT and ride.client_id != user.id:
        raise HTTPException(status_code=403, detail="Este viaje no te pertenece")
    if user.role == UserRole.DRIVER and ride.driver_id != user.id:
        raise HTTPException(status_code=403, detail="Este viaje no te pertenece")
    if user.role == UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="El administrador no cancela viajes desde este endpoint")
    if ride.status not in [RideStatus.SCHEDULED, RideStatus.REQUESTED, RideStatus.ACCEPTED, RideStatus.DRIVER_ARRIVED]:
        raise HTTPException(status_code=409, detail="Este viaje ya no se puede cancelar")
    ride.status = RideStatus.CANCELLED
    ride.cancelled_at = datetime.utcnow()
    add_event(db, ride.id, "CANCELLED", user.id, f"Cancelado por {user.role.value}")
    db.commit()
    result = get_ride_or_404(db, ride.id)
    queue_ride_notifications(background_tasks, result)
    return ride_to_dict(result)


@app.get("/api/admin/summary", response_model=AdminSummary)
def admin_summary(_: User = Depends(require_role(UserRole.ADMIN)), db: Session = Depends(get_db)):
    users = db.scalar(select(func.count()).select_from(User)) or 0
    clients = db.scalar(select(func.count()).select_from(User).where(User.role == UserRole.CLIENT)) or 0
    drivers = db.scalar(select(func.count()).select_from(User).where(User.role == UserRole.DRIVER)) or 0
    drivers_online = db.scalar(
        select(func.count()).select_from(User).where(User.role == UserRole.DRIVER, User.is_online.is_(True))
    ) or 0
    verified = db.scalar(select(func.count()).select_from(DriverProfile).where(DriverProfile.is_verified.is_(True))) or 0
    rides_total = db.scalar(select(func.count()).select_from(Ride)) or 0
    rides_active = db.scalar(select(func.count()).select_from(Ride).where(Ride.status.in_(ACTIVE_STATUSES))) or 0
    completed = db.scalar(select(func.count()).select_from(Ride).where(Ride.status == RideStatus.COMPLETED)) or 0
    gross = db.scalar(
        select(func.coalesce(func.sum(func.coalesce(Ride.final_fare, Ride.estimated_fare)), 0.0)).where(Ride.status == RideStatus.COMPLETED)
    ) or 0.0
    scheduled = db.scalar(select(func.count()).select_from(Ride).where(Ride.status == RideStatus.SCHEDULED)) or 0
    open_emergencies = db.scalar(
        select(func.count()).select_from(EmergencyEvent).where(EmergencyEvent.status != EmergencyStatus.RESOLVED)
    ) or 0
    return {
        "users": users,
        "clients": clients,
        "drivers": drivers,
        "drivers_online": drivers_online,
        "verified_drivers": verified,
        "rides_total": rides_total,
        "rides_active": rides_active,
        "rides_completed": completed,
        "gross_bookings_mxn": round(float(gross), 2),
        "scheduled_rides": scheduled,
        "open_emergencies": open_emergencies,
    }


@app.get("/api/admin/users", response_model=list[AdminUserRow])
def admin_users(_: User = Depends(require_role(UserRole.ADMIN)), db: Session = Depends(get_db)):
    users = db.scalars(select(User).order_by(User.created_at.desc()).options(joinedload(User.driver_profile))).unique().all()
    return [
        {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "phone": user.phone,
            "role": user.role,
            "is_online": user.is_online,
            "created_at": user.created_at,
            "driver_verified": user.driver_profile.is_verified if user.driver_profile else None,
            "plate": user.driver_profile.plate if user.driver_profile else None,
        }
        for user in users
    ]


@app.get("/api/admin/rides", response_model=list[RideOut])
def admin_rides(_: User = Depends(require_role(UserRole.ADMIN)), db: Session = Depends(get_db)):
    rides = db.scalars(select(Ride).order_by(Ride.created_at.desc()).limit(100).options(*ride_options())).unique().all()
    return [ride_to_dict(ride) for ride in rides]


@app.put("/api/admin/drivers/{driver_id}/verify", response_model=MessageResponse)
def verify_driver(
    driver_id: int,
    payload: VerifyDriverRequest,
    background_tasks: BackgroundTasks,
    _: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    profile = db.scalar(select(DriverProfile).where(DriverProfile.user_id == driver_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Chofer no encontrado")
    profile.is_verified = payload.is_verified
    if not payload.is_verified:
        driver = db.get(User, driver_id)
        if driver:
            driver.is_online = False
    db.commit()
    background_tasks.add_task(
        notify_user, driver_id,
        "Cuenta de chofer verificada" if payload.is_verified else "Verificación de chofer revocada",
        "Ya puedes operar en Puebla Ride." if payload.is_verified else "Tu cuenta quedó fuera de línea hasta una nueva verificación.",
        "DRIVER_VERIFICATION",
    )
    return {"message": "Verificación actualizada"}


@app.put("/api/admin/service-areas/{area_id}", response_model=ServiceAreaOut)
def update_service_area(
    area_id: int,
    payload: ServiceAreaUpdate,
    _: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    area = db.get(ServiceArea, area_id)
    if area is None:
        raise HTTPException(status_code=404, detail="Zona no encontrada")
    for key, value in payload.model_dump().items():
        setattr(area, key, value)
    db.commit()
    db.refresh(area)
    return area
