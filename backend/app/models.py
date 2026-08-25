import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, Float, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class UserRole(str, enum.Enum):
    CLIENT = "CLIENT"
    DRIVER = "DRIVER"
    ADMIN = "ADMIN"


class RideStatus(str, enum.Enum):
    REQUESTED = "REQUESTED"
    ACCEPTED = "ACCEPTED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    phone: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, name="user_role"), nullable=False)
    is_online: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    driver_profile: Mapped["DriverProfile | None"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    location: Mapped["UserLocation | None"] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")


class DriverProfile(Base):
    __tablename__ = "driver_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    vehicle_make: Mapped[str] = mapped_column(String(80), nullable=False)
    vehicle_model: Mapped[str] = mapped_column(String(80), nullable=False)
    vehicle_color: Mapped[str] = mapped_column(String(40), nullable=False)
    vehicle_year: Mapped[int] = mapped_column(Integer, nullable=False)
    plate: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    license_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rating: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)

    user: Mapped[User] = relationship(back_populates="driver_profile")


class UserLocation(Base):
    __tablename__ = "user_locations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user: Mapped[User] = relationship(back_populates="location")


class ServiceArea(Base):
    __tablename__ = "service_areas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    center_lat: Mapped[float] = mapped_column(Float, nullable=False)
    center_lng: Mapped[float] = mapped_column(Float, nullable=False)
    radius_km: Mapped[float] = mapped_column(Float, nullable=False, default=20.0)
    base_fare: Mapped[float] = mapped_column(Float, nullable=False, default=28.0)
    per_km: Mapped[float] = mapped_column(Float, nullable=False, default=10.5)
    minimum_fare: Mapped[float] = mapped_column(Float, nullable=False, default=45.0)
    intercity_surcharge: Mapped[float] = mapped_column(Float, nullable=False, default=35.0)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Ride(Base):
    __tablename__ = "rides"
    __table_args__ = (
        Index(
            "uq_active_driver_ride",
            "driver_id",
            unique=True,
            postgresql_where=text("driver_id IS NOT NULL AND status IN ('ACCEPTED','IN_PROGRESS')"),
        ),
        Index(
            "uq_active_client_ride",
            "client_id",
            unique=True,
            postgresql_where=text("status IN ('REQUESTED','ACCEPTED','IN_PROGRESS')"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    driver_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)

    origin_lat: Mapped[float] = mapped_column(Float, nullable=False)
    origin_lng: Mapped[float] = mapped_column(Float, nullable=False)
    origin_address: Mapped[str] = mapped_column(String(255), default="Origen seleccionado", nullable=False)
    destination_lat: Mapped[float] = mapped_column(Float, nullable=False)
    destination_lng: Mapped[float] = mapped_column(Float, nullable=False)
    destination_address: Mapped[str] = mapped_column(String(255), default="Destino seleccionado", nullable=False)

    status: Mapped[RideStatus] = mapped_column(Enum(RideStatus, name="ride_status"), default=RideStatus.REQUESTED, nullable=False, index=True)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_fare: Mapped[float] = mapped_column(Float, nullable=False)
    final_fare: Mapped[float | None] = mapped_column(Float, nullable=True)
    origin_zone: Mapped[str] = mapped_column(String(100), nullable=False, default="Fuera de zona")
    destination_zone: Mapped[str] = mapped_column(String(100), nullable=False, default="Fuera de zona")
    fare_type: Mapped[str] = mapped_column(String(30), nullable=False, default="LOCAL")
    routing_source: Mapped[str] = mapped_column(String(30), nullable=False, default="fallback")
    route_geometry: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_by: Mapped[str | None] = mapped_column(String(30), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    client: Mapped[User] = relationship(foreign_keys=[client_id])
    driver: Mapped[User | None] = relationship(foreign_keys=[driver_id])
    pings: Mapped[list["LocationPing"]] = relationship(back_populates="ride", cascade="all, delete-orphan")
    events: Mapped[list["RideEvent"]] = relationship(back_populates="ride", cascade="all, delete-orphan")


class LocationPing(Base):
    __tablename__ = "location_pings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ride_id: Mapped[int] = mapped_column(ForeignKey("rides.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False, index=True)

    ride: Mapped[Ride] = relationship(back_populates="pings")


class RideEvent(Base):
    __tablename__ = "ride_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ride_id: Mapped[int] = mapped_column(ForeignKey("rides.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    detail: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    ride: Mapped[Ride] = relationship(back_populates="events")
