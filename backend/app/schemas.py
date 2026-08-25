from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from .models import RideStatus, UserRole


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str = Field(min_length=8, max_length=30)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole
    vehicle_make: str | None = None
    vehicle_model: str | None = None
    vehicle_color: str | None = None
    vehicle_year: int | None = None
    plate: str | None = None
    license_number: str | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class DriverProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    vehicle_make: str
    vehicle_model: str
    vehicle_color: str
    vehicle_year: int
    plate: str
    license_number: str
    is_verified: bool
    rating: float


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: EmailStr
    phone: str
    role: UserRole
    is_online: bool
    driver_profile: DriverProfileOut | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class LocationUpdate(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class OnlineUpdate(BaseModel):
    is_online: bool


class RideEstimateRequest(BaseModel):
    origin_lat: float = Field(ge=-90, le=90)
    origin_lng: float = Field(ge=-180, le=180)
    destination_lat: float = Field(ge=-90, le=90)
    destination_lng: float = Field(ge=-180, le=180)


class RideEstimateResponse(BaseModel):
    distance_km: float
    estimated_fare: float
    estimated_minutes: int
    origin_zone: str
    destination_zone: str
    fare_type: str
    routing_source: str
    route_points: list[list[float]]


class RideCreate(RideEstimateRequest):
    origin_address: str = Field(default="Origen seleccionado", max_length=255)
    destination_address: str = Field(default="Destino seleccionado", max_length=255)


class PersonSummary(BaseModel):
    id: int
    name: str
    phone: str
    lat: float | None = None
    lng: float | None = None


class DriverSummary(PersonSummary):
    vehicle: str | None = None
    plate: str | None = None
    is_verified: bool | None = None
    rating: float | None = None


class RideOut(BaseModel):
    id: int
    status: RideStatus
    origin_lat: float
    origin_lng: float
    origin_address: str
    destination_lat: float
    destination_lng: float
    destination_address: str
    distance_km: float
    estimated_minutes: int
    estimated_fare: float
    final_fare: float | None
    origin_zone: str
    destination_zone: str
    fare_type: str
    routing_source: str
    route_points: list[list[float]]
    assigned_by: str | None
    created_at: datetime
    accepted_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    client: PersonSummary
    driver: DriverSummary | None


class NearbyDriver(BaseModel):
    id: int
    name: str
    lat: float
    lng: float
    distance_km: float
    vehicle: str | None = None
    is_verified: bool = False
    rating: float = 5.0


class MessageResponse(BaseModel):
    message: str


class AdminSummary(BaseModel):
    users: int
    clients: int
    drivers: int
    drivers_online: int
    verified_drivers: int
    rides_total: int
    rides_active: int
    rides_completed: int
    gross_bookings_mxn: float


class AdminUserRow(BaseModel):
    id: int
    name: str
    email: EmailStr
    phone: str
    role: UserRole
    is_online: bool
    created_at: datetime
    driver_verified: bool | None = None
    plate: str | None = None


class VerifyDriverRequest(BaseModel):
    is_verified: bool

class ServiceAreaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    center_lat: float
    center_lng: float
    radius_km: float
    base_fare: float
    per_km: float
    minimum_fare: float
    intercity_surcharge: float
    active: bool


class ServiceAreaUpdate(BaseModel):
    radius_km: float = Field(gt=0, le=200)
    base_fare: float = Field(ge=0, le=1000)
    per_km: float = Field(ge=0, le=200)
    minimum_fare: float = Field(ge=0, le=5000)
    intercity_surcharge: float = Field(ge=0, le=5000)
    active: bool
