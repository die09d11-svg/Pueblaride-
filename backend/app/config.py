from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Puebla Ride API"
    database_url: str = "postgresql+psycopg://puebla_ride:puebla_ride@postgres:5432/puebla_ride"
    secret_key: str = "change-this-secret-in-production"
    access_token_expire_minutes: int = 60 * 24 * 7
    demo_data: bool = True
    cors_origins: str = "http://localhost,http://localhost:5173,http://127.0.0.1"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
