import json
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from .config import settings
from .db import Base, SessionLocal, engine, get_db
from .deps import get_current_user, require_role
from .models import (
    DriverProfile,
    LocationPing,
    Ride,
    RideEvent,
    RideStatus,
    ServiceArea,
    User,
    UserLocation,
    UserRole,
)
from .presenters import ride_to_dict
from .pricing import calculate_fare
from .realtime import manager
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
    ServiceAreaOut,
    ServiceAreaUpdate,
    TokenResponse,
    UserOut,
    VerifyDriverRequest,
)
from .security import create_access_token, decode_access_token, hash_password, verify_password
from .seed import seed_demo_data, seed_reference_data
from .services import haversine_km


ACTIVE_STATUSES = [RideStatus.REQUESTED, RideStatus.ACCEPTED, RideStatus.IN_PROGRESS]
DRIVER_BUSY_STATUSES = [RideStatus.ACCEPTED, RideStatus.IN_PROGRESS]


def ride_options():
    return (
        joinedload(Ride.client).joinedload(User.location),
        joinedload(Ride.driver).joinedload(User.location),
        joinedload(Ride.driver).joinedload(User.driver_profile),
    )


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_reference_data(db)
        if settings.demo_data:
            seed_demo_data(db)
    finally:
        db.close()
    yield


app = FastAPI(title=settings.app_name, version="2.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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
    drivers = db.scalars(
        select(User)
        .where(User.role == UserRole.DRIVER, User.is_online.is_(True))
        .options(joinedload(User.location), joinedload(User.driver_profile))
    ).unique().all()

    candidates = []
    for driver in drivers:
        if not driver.location:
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
    if not driver.location or driver_has_active_ride(db, driver.id):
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


def queue_ride_notifications(background_tasks: BackgroundTasks, ride: Ride):
    background_tasks.add_task(manager.send_user, ride.client_id, {"type": "ride_update", "ride_id": ride.id, "status": ride.status.value})
    if ride.driver_id:
        background_tasks.add_task(manager.send_user, ride.driver_id, {"type": "ride_update", "ride_id": ride.id, "status": ride.status.value})


@app.get("/api/health")
def health():
    return {"status": "ok", "service": settings.app_name, "version": "2.0.0"}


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
    location = db.scalar(select(UserLocation).where(UserLocation.user_id == user.id))
    if location is None:
        location = UserLocation(user_id=user.id, lat=payload.lat, lng=payload.lng)
        db.add(location)
    else:
        location.lat = payload.lat
        location.lng = payload.lng
        location.updated_at = datetime.utcnow()

    ride = db.scalar(select(Ride).where(active_ride_query(user)).order_by(Ride.created_at.desc()))
    other_user_id = None
    if ride:
        db.add(LocationPing(ride_id=ride.id, user_id=user.id, lat=payload.lat, lng=payload.lng))
        other_user_id = ride.driver_id if user.role == UserRole.CLIENT else ride.client_id
    db.commit()

    if other_user_id:
        background_tasks.add_task(
            manager.send_user,
            other_user_id,
            {"type": "location", "user_id": user.id, "ride_id": ride.id, "lat": payload.lat, "lng": payload.lng},
        )
    return {"message": "Ubicación actualizada"}


@app.put("/api/driver/online", response_model=MessageResponse)
def set_online(
    payload: OnlineUpdate,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_role(UserRole.DRIVER)),
    db: Session = Depends(get_db),
):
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
    return {
        "distance_km": route.distance_km,
        "estimated_fare": fare.fare,
        "estimated_minutes": route.duration_minutes,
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
    if db.scalar(select(Ride).where(active_ride_query(user))):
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
    ride = Ride(
        client_id=user.id,
        origin_lat=payload.origin_lat,
        origin_lng=payload.origin_lng,
        origin_address=payload.origin_address,
        destination_lat=payload.destination_lat,
        destination_lng=payload.destination_lng,
        destination_address=payload.destination_address,
        distance_km=route.distance_km,
        estimated_minutes=route.duration_minutes,
        estimated_fare=fare.fare,
        origin_zone=fare.origin_zone,
        destination_zone=fare.destination_zone,
        fare_type=fare.fare_type,
        routing_source=route.source,
        route_geometry=json.dumps(route.points),
    )
    db.add(ride)
    try:
        db.flush()
        add_event(db, ride.id, "REQUESTED", user.id)
        auto_assign_ride(db, ride)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="No fue posible asignar el viaje; intenta nuevamente")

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
    if ride.status != RideStatus.ACCEPTED:
        raise HTTPException(status_code=409, detail="El viaje debe estar aceptado antes de iniciarse")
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
    add_event(db, ride.id, "COMPLETED", user.id)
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
    if ride.status not in [RideStatus.REQUESTED, RideStatus.ACCEPTED]:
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
    _: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    profile = db.scalar(select(DriverProfile).where(DriverProfile.user_id == driver_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="Chofer no encontrado")
    profile.is_verified = payload.is_verified
    db.commit()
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
