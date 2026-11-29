from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite+aiosqlite:///./clinicflow.db"
    # No defaults for the two secrets. The app refuses to start without them.
    jwt_secret: str
    field_key: str  # Fernet key used for sensitive columns

    token_minutes: int = 30
    fhir_base: str = "https://hapi.fhir.org/baseR4"
    # Marks the patients this app created, so we can find them again on a shared server.
    mrn_system: str = "https://clinicflow.example/mrn"
    visit_system: str = "https://clinicflow.example/visit"

    # SMART on FHIR. Only servers on this list may be launched from, comma separated.
    # Without a list the app would fetch whatever address a launch link names.
    smart_issuers: str = "https://launch.smarthealthit.org/v/r4/fhir"
    smart_client_id: str = "clinicflow"
    # The public SMART sandbox wants a launch-options string even when the user starts from
    # ClinicFlow. "e30" is {} in base64, meaning no preset options. Set this to empty for a server
    # that does not use one.
    smart_standalone_launch: str = "e30"
    # Where the EHR sends the browser back after sign-in. It must be a public address of this API.
    smart_redirect_uri: str = "http://localhost:8000/smart/callback"
    # Where the browser goes once the SMART sign-in is done.
    app_url: str = "http://localhost:5173"

    @property
    def smart_issuer_list(self) -> list[str]:
        return [i.strip().rstrip("/") for i in self.smart_issuers.split(",") if i.strip()]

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
