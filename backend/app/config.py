from pydantic import field_validator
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

    @field_validator("database_url")
    @classmethod
    def use_the_async_driver(cls, url: str) -> str:
        # Hosts such as Render hand out plain postgres:// URLs. SQLAlchemy needs to be told
        # to use asyncpg for them.
        for plain in ("postgres://", "postgresql://"):
            if url.startswith(plain):
                return "postgresql+asyncpg://" + url.removeprefix(plain)
        return url


settings = Settings()
