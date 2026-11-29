from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite+aiosqlite:///./clinicflow.db"
    # No defaults for the two secrets. The app refuses to start without them.
    jwt_secret: str
    field_key: str  # Fernet key used for sensitive columns

    token_minutes: int = 60
    fhir_base: str = "https://hapi.fhir.org/baseR4"
    # Marks the patients this app created, so we can find them again on a shared server.
    mrn_system: str = "https://clinicflow.example/mrn"


settings = Settings()
