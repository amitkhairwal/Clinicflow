from cryptography.fernet import Fernet

from app.config import Settings


def make(url: str) -> str:
    return Settings(
        database_url=url, jwt_secret="x" * 40, field_key=Fernet.generate_key().decode()
    ).database_url


def test_plain_postgres_urls_get_the_async_driver() -> None:
    assert make("postgres://u:p@host/db") == "postgresql+asyncpg://u:p@host/db"
    assert make("postgresql://u:p@host/db") == "postgresql+asyncpg://u:p@host/db"


def test_urls_that_already_name_a_driver_are_left_alone() -> None:
    assert make("postgresql+asyncpg://u:p@host/db") == "postgresql+asyncpg://u:p@host/db"
    assert make("sqlite+aiosqlite:///./x.db") == "sqlite+aiosqlite:///./x.db"
