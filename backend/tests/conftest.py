import os
import tempfile
from collections.abc import AsyncIterator

from cryptography.fernet import Fernet

# Settings are read when the app is imported, so these have to be set first.
_db = os.path.join(tempfile.mkdtemp(), "test.db")
# TEST_DATABASE_URL points the same tests at Postgres. Without it they use a throwaway SQLite file.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite+aiosqlite:///{_db}")
os.environ["JWT_SECRET"] = "test-secret-with-enough-length-for-hs256"
os.environ["FIELD_KEY"] = Fernet.generate_key().decode()

import httpx  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import Base, Session, engine  # noqa: E402
from app.fhir import FhirClient, get_fhir, get_http  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.security import hash_password  # noqa: E402
from tests.fake_fhir import FakeFhir  # noqa: E402
from tests.fake_smart import FakeSmart  # noqa: E402

PASSWORD = "a-long-test-password"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def fhir() -> AsyncIterator[FakeFhir]:
    fake = FakeFhir()
    http = httpx.AsyncClient(transport=httpx.MockTransport(fake.handle))
    app.dependency_overrides[get_fhir] = lambda: FhirClient(http)
    yield fake
    app.dependency_overrides.clear()
    await http.aclose()


@pytest.fixture
async def client(fhir: FakeFhir) -> AsyncIterator[httpx.AsyncClient]:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with Session() as session:
        for email, role in [
            ("admin@t.test", "admin"),
            ("doctor@t.test", "clinician"),
            ("desk@t.test", "front_desk"),
            ("interface@t.test", "interface"),
        ]:
            session.add(User(email=email, password_hash=hash_password(PASSWORD), role=role))
        await session.commit()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c
    # Each test runs in its own event loop, and a pooled asyncpg connection cannot cross loops.
    await engine.dispose()


async def sign_in(client: httpx.AsyncClient, email: str) -> dict[str, str]:
    r = await client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
async def smart(client: httpx.AsyncClient) -> AsyncIterator[FakeSmart]:
    fake = FakeSmart()
    http = httpx.AsyncClient(transport=httpx.MockTransport(fake.handle))
    app.dependency_overrides[get_http] = lambda: http
    yield fake
    await http.aclose()


@pytest.fixture
async def desk(client: httpx.AsyncClient) -> dict[str, str]:
    return await sign_in(client, "desk@t.test")


@pytest.fixture
async def doctor(client: httpx.AsyncClient) -> dict[str, str]:
    return await sign_in(client, "doctor@t.test")


@pytest.fixture
async def interface(client: httpx.AsyncClient) -> dict[str, str]:
    return await sign_in(client, "interface@t.test")


@pytest.fixture
async def admin(client: httpx.AsyncClient) -> dict[str, str]:
    return await sign_in(client, "admin@t.test")


async def raw(sql: str) -> list[tuple[object, ...]]:
    """Reads the database directly, around the app's own models."""
    async with engine.connect() as conn:
        return [tuple(r) for r in await conn.execute(text(sql))]
