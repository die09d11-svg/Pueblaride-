from sqlalchemy import select
from sqlalchemy.orm import joinedload
from sqlalchemy.orm import Session

from .models import DriverProfile, ServiceArea, User, UserRole
from .security import hash_password


SERVICE_AREAS = [
    # Zonas operativas configurables; no representan límites municipales oficiales.
    ("Puebla", 19.0478, -98.2072, 24.0, 28.0, 10.5, 45.0, 35.0),
    ("Cholula", 19.0641, -98.3035, 12.0, 28.0, 10.5, 45.0, 35.0),
    ("Atlixco", 18.9082, -98.4361, 18.0, 30.0, 10.8, 48.0, 40.0),
    ("Tehuacán", 18.4642, -97.3974, 22.0, 30.0, 10.8, 48.0, 45.0),
    ("Teziutlán", 19.8173, -97.3599, 18.0, 30.0, 11.0, 50.0, 45.0),
    ("Huauchinango", 20.1738, -98.0549, 18.0, 30.0, 11.0, 50.0, 45.0),
    ("Zacatlán", 19.9355, -97.9613, 18.0, 30.0, 11.0, 50.0, 45.0),
    ("Izúcar de Matamoros", 18.6016, -98.4615, 18.0, 30.0, 10.8, 48.0, 40.0),
    ("San Martín Texmelucan", 19.2843, -98.4389, 18.0, 30.0, 10.8, 48.0, 40.0),
    ("Acatlán de Osorio", 18.2022, -98.0486, 18.0, 32.0, 11.2, 52.0, 45.0),
    ("Tepexi de Rodríguez", 18.5279, -97.9296, 18.0, 32.0, 11.2, 52.0, 45.0),
]


def seed_reference_data(db: Session) -> None:
    if db.scalar(select(ServiceArea.id).limit(1)) is None:
        db.add_all(
            [
                ServiceArea(
                    name=name,
                    center_lat=lat,
                    center_lng=lng,
                    radius_km=radius,
                    base_fare=base,
                    per_km=per_km,
                    minimum_fare=minimum,
                    intercity_surcharge=surcharge,
                )
                for name, lat, lng, radius, base, per_km, minimum, surcharge in SERVICE_AREAS
            ]
        )
        db.commit()


def seed_demo_data(db: Session) -> None:
    if db.scalar(select(User.id).limit(1)) is not None:
        return

    client = User(
        name="Cliente Demo",
        email="cliente@demo.mx",
        phone="2221000001",
        password_hash=hash_password("Demo1234"),
        role=UserRole.CLIENT,
    )
    driver = User(
        name="Chofer Demo",
        email="chofer@demo.mx",
        phone="2221000002",
        password_hash=hash_password("Demo1234"),
        role=UserRole.DRIVER,
        is_online=False,
    )
    driver2 = User(
        name="Chofer Provincia",
        email="chofer2@demo.mx",
        phone="2221000003",
        password_hash=hash_password("Demo1234"),
        role=UserRole.DRIVER,
        is_online=False,
    )
    admin = User(
        name="Administrador Demo",
        email="admin@demo.mx",
        phone="2221000004",
        password_hash=hash_password("Admin1234"),
        role=UserRole.ADMIN,
    )
    db.add_all([client, driver, driver2, admin])
    db.flush()

    driver.driver_profile = DriverProfile(
        user_id=driver.id,
        vehicle_make="Nissan",
        vehicle_model="Versa",
        vehicle_color="Blanco",
        vehicle_year=2022,
        plate="PUE-DEMO-1",
        license_number="LIC-DEMO-001",
        is_verified=True,
        rating=4.9,
    )
    driver2.driver_profile = DriverProfile(
        user_id=driver2.id,
        vehicle_make="Chevrolet",
        vehicle_model="Aveo",
        vehicle_color="Gris",
        vehicle_year=2021,
        plate="PUE-DEMO-2",
        license_number="LIC-DEMO-002",
        is_verified=True,
        rating=4.8,
    )
    # No sembramos ubicaciones ficticias. El navegador debe aportar una lectura
    # real antes de mostrar al usuario o poner un chofer en línea.
    db.commit()


LEGACY_DEMO_LOCATIONS = {
    "cliente@demo.mx": (19.0414, -98.2063),
    "chofer@demo.mx": (19.0520, -98.2130),
    "chofer2@demo.mx": (19.0810, -98.2700),
}


def sanitize_legacy_demo_locations(db: Session) -> None:
    """Remove exact fake v3.x demo coordinates from existing installations."""
    changed = False
    for email, (lat, lng) in LEGACY_DEMO_LOCATIONS.items():
        user = db.scalar(
            select(User).where(User.email == email).options(joinedload(User.location))
        )
        if user is None:
            continue
        loc = user.location
        if (
            loc is not None
            and abs(loc.lat - lat) < 1e-9
            and abs(loc.lng - lng) < 1e-9
            and getattr(loc, "accuracy_m", None) is None
        ):
            db.delete(loc)
            changed = True
            if user.role == UserRole.DRIVER:
                user.is_online = False
        elif user.role == UserRole.DRIVER and loc is None and user.is_online:
            user.is_online = False
            changed = True
    if changed:
        db.commit()
