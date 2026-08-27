from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Puebla Ride API"
    database_url: str = "postgresql+psycopg://puebla_ride:puebla_ride@postgres:5432/puebla_ride"
    secret_key: str = "change-this-secret-in-production"
    access_token_expire_minutes: int = 60 * 24 * 7
    demo_data: bool = True
    cors_origins: str = "http://localhost,http://localhost:5173,http://127.0.0.1"

    routing_url: str = "https://router.project-osrm.org"
    routing_timeout_seconds: float = 5.0
    geocoding_url: str = "https://nominatim.openstreetmap.org"
    geocoding_timeout_seconds: float = 5.0
    geocoding_user_agent: str = "PueblaRide/3.7.1"
    redis_url: str | None = None

    auto_assign_radius_km: float = 35.0
    intercity_per_km_mxn: float = 12.5
    intercity_minimum_fare_mxn: float = 90.0
    scheduled_dispatch_lead_minutes: int = 20
    scheduled_worker_seconds: int = 30

    platform_commission_rate: float = 0.12
    payments_mode: str = "manual"  # manual | demo | external
    card_payments_enabled: bool = False

    upload_dir: str = "/app/uploads"
    max_document_mb: int = 8

    driver_arrival_radius_m: float = 70.0
    driver_arrival_max_accuracy_m: float = 120.0
    driver_online_max_accuracy_m: float = 200.0
    driver_location_max_age_seconds: int = 90
    pickup_boarding_buffer_minutes: int = 2
    database_startup_retries: int = 40
    database_startup_retry_seconds: float = 2.0

    vapid_public_key: str | None = None
    vapid_private_key: str | None = None
    vapid_subject: str = "mailto:admin@pueblaride.local"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def web_push_enabled(self) -> bool:
        return bool(self.vapid_public_key and self.vapid_private_key)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
