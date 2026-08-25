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
    auto_assign_radius_km: float = 35.0
    intercity_per_km_mxn: float = 12.5
    intercity_minimum_fare_mxn: float = 90.0

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
