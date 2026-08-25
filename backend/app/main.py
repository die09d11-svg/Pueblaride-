from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from .config import settings
from .db import Base, SessionLocal, engine, get_db
from .deps import get_current_user, require_role
from .models import DriverProfile, Ride, RideStatus, User, UserLocation, UserRole
from .presenters import ride_to_dict
from .schemas import (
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
    TokenResponse,
    UserOut,
)
from .security import create_access_token, hash_password, verify_password
from .seed import seed_demo_data
from .services import estimate_ride, haversine_km


ACTIVE_STATUSES = [RideStatus.REQUESTED, RideStatus.ACCEPTED, RideStatus.IN_PROGRESS]


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    if settings.demo_data:
        db = SessionLocal()
        try:
            seed_demo_data(db)
        finally:
            db.close()
    yield


app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_ride_or_404(db: Session, ride_id: int) -> Ride:
    ride = db.scalar(
        select(Ride)
        .where(Ride.id == ride_id)
        .options(
            joinedload(Ride.client).joinedload(User.location),
            joinedload(Ride.driver).joinedload(User.location),
            joinedload(Ride.driver).joinedload(User.driver_profile),
        )
    )
    if ride is None:
        raise HTTPException(status_code=404, detail="Viaje no encontrado")
    return ride


def active_ride_query(user: User):
    if user.role == UserRole.CLIENT:
        return and_(Ride.client_id == user.id, Ride.status.in_(ACTIVE_STATUSES))
    return and_(Ride.driver_id == user.id, Ride.status.in_(ACTIVE_STATUSES))


@app.get("/api/health")
def health():
    return {"status": "ok", "service": settings.app_name}


@app.post("/api/auth/register", response_model=TokenResponse, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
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
    user = db.scalar(select(User).where(User.email == str(payload.email).lower()).options(joinedload(User.driver_profile)))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")
    return {"access_token": create_access_token(user.id), "user": user}


@app.get("/api/auth/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@app.put("/api/location", response_model=MessageResponse)
def update_location(payload: LocationUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    location = db.scalar(select(UserLocation).where(UserLocation.user_id == user.id))
    if location is None:
        location = UserLocation(user_id=user.id, lat=payload.lat, lng=payload.lng)
        db.add(location)
    else:
        location.lat = payload.lat
        location.lng = payload.lng
        location.updated_at = datetime.utcnow()
    db.commit()
    return {"message": "Ubicación actualizada"}


@app.put("/api/driver/online", response_model=MessageResponse)
def set_online(payload: OnlineUpdate, user: User = Depends(require_role(UserRole.DRIVER)), db: Session = Depends(get_db)):
    user.is_online = payload.is_online
    db.commit()
    return {"message": "Estado actualizado"}


@app.get("/api/drivers/nearby", response_model=list[NearbyDriver])
def nearby_drivers(
    lat: float = Query(ge=-90, le=90),
    lng: float = Query(ge=-180, le=180),
    radius_km: float = Query(default=25, ge=1, le=150),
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
        if not driver.location:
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
                }
            )
    return sorted(result, key=lambda item: item["distance_km"])


@app.post("/api/rides/estimate", response_model=RideEstimateResponse)
def ride_estimate(payload: RideEstimateRequest, _: User = Depends(get_current_user)):
    distance, fare, minutes = estimate_ride(
        payload.origin_lat, payload.origin_lng, payload.destination_lat, payload.destination_lng
    )
    return {"distance_km": distance, "estimated_fare": fare, "estimated_minutes": minutes}


@app.post("/api/rides", response_model=RideOut, status_code=201)
def create_ride(
    payload: RideCreate,
    user: User = Depends(require_role(UserRole.CLIENT)),
    db: Session = Depends(get_db),
):
    existing = db.scalar(select(Ride).where(active_ride_query(user)))
    if existing:
        raise HTTPException(status_code=409, detail="Ya tienes un viaje activo")

    distance, fare, _ = estimate_ride(
        payload.origin_lat, payload.origin_lng, payload.destination_lat, payload.destination_lng
    )
    ride = Ride(
        client_id=user.id,
        origin_lat=payload.origin_lat,
        origin_lng=payload.origin_lng,
        origin_address=payload.origin_address,
        destination_lat=payload.destination_lat,
        destination_lng=payload.destination_lng,
        destination_address=payload.destination_address,
        distance_km=distance,
        estimated_fare=fare,
    )
    db.add(ride)
    db.commit()
    return ride_to_dict(get_ride_or_404(db, ride.id))


@app.get("/api/rides/current", response_model=RideOut | None)
def current_ride(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ride = db.scalar(
        select(Ride)
        .where(active_ride_query(user))
        .order_by(Ride.created_at.desc())
        .options(
            joinedload(Ride.client).joinedload(User.location),
            joinedload(Ride.driver).joinedload(User.location),
            joinedload(Ride.driver).joinedload(User.driver_profile),
        )
    )
    return ride_to_dict(ride) if ride else None


@app.get("/api/rides/history", response_model=list[RideOut])
def ride_history(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    condition = Ride.client_id == user.id if user.role == UserRole.CLIENT else Ride.driver_id == user.id
    rides = db.scalars(
        select(Ride)
        .where(condition)
        .order_by(Ride.created_at.desc())
        .limit(50)
        .options(
            joinedload(Ride.client).joinedload(User.location),
            joinedload(Ride.driver).joinedload(User.location),
            joinedload(Ride.driver).joinedload(User.driver_profile),
        )
    ).unique().all()
    return [ride_to_dict(ride) for ride in rides]


@app.get("/api/rides/available", response_model=list[RideOut])
def available_rides(
    user: User = Depends(require_role(UserRole.DRIVER)),
    db: Session = Depends(get_db),
):
    if not user.is_online:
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
    user: User = Depends(require_role(UserRole.DRIVER)),
    db: Session = Depends(get_db),
):
    if not user.is_online:
        raise HTTPException(status_code=409, detail="Debes estar en línea para aceptar viajes")
    if db.scalar(select(Ride).where(active_ride_query(user))):
        raise HTTPException(status_code=409, detail="Ya tienes un viaje activo")

    ride = db.scalar(select(Ride).where(Ride.id == ride_id).with_for_update())
    if ride is None:
        raise HTTPException(status_code=404, detail="Viaje no encontrado")
    if ride.status != RideStatus.REQUESTED:
        raise HTTPException(status_code=409, detail="Otro chofer ya tomó este viaje")

    ride.driver_id = user.id
    ride.status = RideStatus.ACCEPTED
    ride.accepted_at = datetime.utcnow()
    db.commit()
    return ride_to_dict(get_ride_or_404(db, ride.id))


@app.post("/api/rides/{ride_id}/start", response_model=RideOut)
def start_ride(
    ride_id: int,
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
    db.commit()
    return ride_to_dict(get_ride_or_404(db, ride.id))


@app.post("/api/rides/{ride_id}/complete", response_model=RideOut)
def complete_ride(
    ride_id: int,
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
    db.commit()
    return ride_to_dict(get_ride_or_404(db, ride.id))


@app.post("/api/rides/{ride_id}/cancel", response_model=RideOut)
def cancel_ride(ride_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ride = get_ride_or_404(db, ride_id)
    authorized = ride.client_id == user.id or ride.driver_id == user.id
    if not authorized:
        raise HTTPException(status_code=403, detail="No puedes cancelar este viaje")
    if ride.status in [RideStatus.COMPLETED, RideStatus.CANCELLED]:
        raise HTTPException(status_code=409, detail="El viaje ya está cerrado")
    if ride.status == RideStatus.IN_PROGRESS:
        raise HTTPException(status_code=409, detail="Un viaje en curso no puede cancelarse desde esta versión")
    ride.status = RideStatus.CANCELLED
    db.commit()
    return ride_to_dict(get_ride_or_404(db, ride.id))
