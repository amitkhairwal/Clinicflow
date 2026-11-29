import httpx
import pytest

from tests.test_phi import register

pytestmark = pytest.mark.anyio

SLOT = {"start": "2026-12-01T09:30:00+05:30", "end": "2026-12-01T10:00:00+05:30"}


async def test_book_and_list_an_appointment(
    client: httpx.AsyncClient, desk: dict[str, str], doctor: dict[str, str]
) -> None:
    pid = await register(client, desk)
    booked = await client.post(
        "/appointments", json={"patient_id": pid, "reason": "Follow-up", **SLOT}, headers=desk
    )
    assert booked.status_code == 201
    assert booked.json()["status"] == "booked"

    listed = await client.get(f"/appointments?patient_id={pid}", headers=doctor)
    assert [a["id"] for a in listed.json()] == [booked.json()["id"]]
    assert listed.json()[0]["reason"] == "Follow-up"


async def test_a_clinician_can_read_but_not_book(
    client: httpx.AsyncClient, desk: dict[str, str], doctor: dict[str, str]
) -> None:
    pid = await register(client, desk)
    r = await client.post("/appointments", json={"patient_id": pid, **SLOT}, headers=doctor)
    assert r.status_code == 403


async def test_booking_for_an_unknown_patient_is_a_404(
    client: httpx.AsyncClient, desk: dict[str, str]
) -> None:
    r = await client.post("/appointments", json={"patient_id": "404", **SLOT}, headers=desk)
    assert r.status_code == 404


@pytest.mark.parametrize(
    "slot",
    [
        {"start": "2026-12-01T10:00:00+05:30", "end": "2026-12-01T09:30:00+05:30"},  # ends first
        {"start": "2026-12-01T09:30:00", "end": "2026-12-01T10:00:00"},  # no timezone
    ],
)
async def test_bad_times_are_rejected(
    client: httpx.AsyncClient, desk: dict[str, str], slot: dict[str, str]
) -> None:
    pid = await register(client, desk)
    r = await client.post("/appointments", json={"patient_id": pid, **slot}, headers=desk)
    assert r.status_code == 422
