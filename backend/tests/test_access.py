import httpx
import pytest

from tests.conftest import PASSWORD, raw

pytestmark = pytest.mark.anyio

PATIENT = {
    "given": "Asha",
    "family": "Verma",
    "birth_date": "1990-04-12",
    "gender": "female",
    "phone": "+91 98765 43210",
}


async def test_login_rejects_a_wrong_password_and_an_unknown_email_the_same_way(
    client: httpx.AsyncClient,
) -> None:
    wrong = await client.post("/auth/login", json={"email": "desk@t.test", "password": "nope"})
    unknown = await client.post("/auth/login", json={"email": "who@t.test", "password": PASSWORD})
    assert (wrong.status_code, wrong.json()) == (unknown.status_code, unknown.json())
    assert wrong.status_code == 401


async def test_no_token_no_entry(client: httpx.AsyncClient) -> None:
    assert (await client.get("/patients")).status_code == 401
    bad = {"Authorization": "Bearer not-a-token"}
    assert (await client.get("/patients", headers=bad)).status_code == 401


async def test_front_desk_can_register_and_read_a_patient(
    client: httpx.AsyncClient, desk: dict[str, str]
) -> None:
    made = await client.post("/patients", json=PATIENT, headers=desk)
    assert made.status_code == 201
    found = await client.get(f"/patients/{made.json()['id']}", headers=desk)
    assert found.status_code == 200
    assert found.json()["family"] == "Verma"
    assert found.json()["phone"] == "+91 98765 43210"


async def test_a_clinician_cannot_register_patients_and_the_attempt_is_logged(
    client: httpx.AsyncClient, doctor: dict[str, str], admin: dict[str, str]
) -> None:
    r = await client.post("/patients", json=PATIENT, headers=doctor)
    assert r.status_code == 403

    entries = (await client.get("/audit?outcome=denied", headers=admin)).json()
    assert [(e["action"], e["resource"]) for e in entries] == [("POST", "/patients")]


async def test_each_role_sees_only_its_own_part(
    client: httpx.AsyncClient,
    desk: dict[str, str],
    doctor: dict[str, str],
    admin: dict[str, str],
) -> None:
    pid = (await client.post("/patients", json=PATIENT, headers=desk)).json()["id"]

    assert (await client.get(f"/patients/{pid}", headers=doctor)).status_code == 200
    assert (
        await client.get(f"/patients/{pid}", headers=admin)
    ).status_code == 403  # admin runs the system, not charts
    assert (await client.get("/audit", headers=desk)).status_code == 403
    assert (await client.get("/audit", headers=doctor)).status_code == 403
    assert (await client.get(f"/patients/{pid}/notes", headers=desk)).status_code == 403


async def test_only_an_admin_creates_users(
    client: httpx.AsyncClient, desk: dict[str, str], admin: dict[str, str]
) -> None:
    body = {"email": "new@example.com", "password": "another-long-password", "role": "clinician"}
    assert (await client.post("/users", json=body, headers=desk)).status_code == 403
    assert (await client.post("/users", json=body, headers=admin)).status_code == 201
    assert (await client.post("/users", json=body, headers=admin)).status_code == 409


async def test_passwords_are_stored_hashed(client: httpx.AsyncClient) -> None:
    (stored,) = (await raw("select password_hash from users where email = 'desk@t.test'"))[0]
    assert isinstance(stored, str)
    assert PASSWORD not in stored
    assert stored.startswith("$argon2")
