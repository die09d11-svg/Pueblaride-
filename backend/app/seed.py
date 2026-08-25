from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import DriverProfile, User, UserLocation, UserRole
from .security import hash_password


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
        is_online=True,
    )
    db.add_all([client, driver])
    db.flush()

    driver.driver_profile = DriverProfile(
        user_id=driver.id,
        vehicle_make="Nissan",
        vehicle_model="Versa",
        vehicle_color="Blanco",
        vehicle_year=2022,
        plate="PUE-DEMO-1",
        license_number="LIC-DEMO-001",
    )
    client.location = UserLocation(user_id=client.id, lat=19.0414, lng=-98.2063)
    driver.location = UserLocation(user_id=driver.id, lat=19.0520, lng=-98.2130)
    db.commit()
