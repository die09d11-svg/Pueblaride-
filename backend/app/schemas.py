from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from .models import DocumentStatus, EmergencyStatus, PaymentMethod, PaymentStatus, RideStatus, UserRole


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
    accuracy_m: float | None = Field(default=None, ge=0, le=5000)


class OnlineUpdate(BaseModel):
    is_online: bool


class RideEstimateRequest(BaseModel):
    origin_lat: float = Field(ge=-90, le=90)
    origin_lng: float = Field(ge=-180, le=180)
    destination_lat: float = Field(ge=-90, le=90)
    destination_lng: float = Field(ge=-180, le=180)
    scheduled_for: datetime | None = None


class RideEstimateResponse(BaseModel):
    distance_km: float
    estimated_fare: float
    estimated_minutes: int
    surge_multiplier: float = 1.0
    origin_zone: str
    destination_zone: str
    fare_type: str
    routing_source: str
    route_points: list[list[float]]


class RideCreate(RideEstimateRequest):
    origin_address: str = Field(default="Origen seleccionado", max_length=255)
    destination_address: str = Field(default="Destino seleccionado", max_length=255)
    payment_method: PaymentMethod = PaymentMethod.CASH
    passenger_count: int = Field(default=1, ge=1, le=6)
    trip_notes: str | None = Field(default=None, max_length=500)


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
    platform_fee: float | None = None
    driver_payout: float | None = None
    surge_multiplier: float = 1.0
    origin_zone: str
    destination_zone: str
    fare_type: str
    routing_source: str
    route_points: list[list[float]]
    assigned_by: str | None
    payment_method: PaymentMethod
    payment_status: PaymentStatus
    scheduled_for: datetime | None = None
    passenger_count: int = 1
    trip_notes: str | None = None
    share_token: str | None = None
    created_at: datetime
    accepted_at: datetime | None
    arrived_at: datetime | None = None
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


class RideLiveOut(BaseModel):
    ride_id: int
    status: RideStatus
    active_leg: str
    driver_lat: float | None = None
    driver_lng: float | None = None
    driver_accuracy_m: float | None = None
    driver_location_updated_at: datetime | None = None
    client_lat: float | None = None
    client_lng: float | None = None
    client_accuracy_m: float | None = None
    client_location_updated_at: datetime | None = None
    client_distance_to_pickup_m: float | None = None
    driver_distance_to_pickup_km: float | None = None
    driver_distance_to_destination_km: float | None = None
    pickup_eta_minutes: int | None = None
    pickup_eta_at: datetime | None = None
    destination_eta_minutes: int | None = None
    destination_eta_at: datetime | None = None
    routing_source: str | None = None
    route_points: list[list[float]] = Field(default_factory=list)
    generated_at: datetime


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
    scheduled_rides: int = 0
    open_emergencies: int = 0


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


class GeocodeOut(BaseModel):
    label: str
    lat: float
    lng: float
    category: str | None = None


class EmergencyContactCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=8, max_length=30)
    relationship_name: str | None = Field(default=None, max_length=80)


class EmergencyContactOut(EmergencyContactCreate):
    id: int
    created_at: datetime


class SosCreate(BaseModel):
    note: str | None = Field(default=None, max_length=255)


class EmergencyEventOut(BaseModel):
    id: int
    ride_id: int
    user_id: int
    lat: float | None
    lng: float | None
    status: EmergencyStatus
    note: str | None
    created_at: datetime
    resolved_at: datetime | None


class EmergencyUpdate(BaseModel):
    status: EmergencyStatus


class RatingCreate(BaseModel):
    score: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=500)


class RatingOut(BaseModel):
    id: int
    ride_id: int
    author_id: int
    target_id: int
    score: int
    comment: str | None
    created_at: datetime


class ChatMessageCreate(BaseModel):
    body: str = Field(min_length=1, max_length=1000)


class ChatMessageOut(BaseModel):
    id: int
    ride_id: int
    sender_id: int
    sender_name: str
    body: str
    created_at: datetime


class DriverDocumentOut(BaseModel):
    id: int
    driver_id: int
    document_type: str
    original_name: str
    content_type: str
    status: DocumentStatus
    review_note: str | None
    uploaded_at: datetime
    reviewed_at: datetime | None


class DocumentReview(BaseModel):
    status: DocumentStatus
    review_note: str | None = Field(default=None, max_length=255)


class PaymentConfigOut(BaseModel):
    cash_enabled: bool = True
    transfer_enabled: bool = True
    card_enabled: bool
    mode: str
    commission_rate: float


class PaymentRecordOut(BaseModel):
    id: int
    ride_id: int
    method: PaymentMethod
    status: PaymentStatus
    amount_mxn: float
    provider: str
    provider_reference: str | None
    created_at: datetime
    paid_at: datetime | None


class ShareRideOut(BaseModel):
    ride_id: int
    status: RideStatus
    origin_address: str
    destination_address: str
    origin_lat: float
    origin_lng: float
    destination_lat: float
    destination_lng: float
    driver_name: str | None
    vehicle: str | None
    plate: str | None
    driver_lat: float | None
    driver_lng: float | None
    scheduled_for: datetime | None
    started_at: datetime | None
    completed_at: datetime | None


class NotificationOut(BaseModel):
    id: int
    user_id: int
    ride_id: int | None
    notification_type: str
    title: str
    body: str
    data: dict | None = None
    read_at: datetime | None
    created_at: datetime


class NotificationListOut(BaseModel):
    items: list[NotificationOut]
    unread_count: int


class NotificationConfigOut(BaseModel):
    push_enabled: bool
    vapid_public_key: str | None = None
    arrival_radius_m: float


class PushSubscriptionCreate(BaseModel):
    endpoint: str = Field(min_length=10, max_length=4096)
    p256dh: str = Field(min_length=10, max_length=4096)
    auth: str = Field(min_length=4, max_length=1024)
    expiration_time: float | None = None


class PushSubscriptionDelete(BaseModel):
    endpoint: str = Field(min_length=10, max_length=4096)
