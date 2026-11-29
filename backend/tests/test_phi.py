from datetime import date, timedelta

import httpx
import pytest

from tests.conftest import raw
from tests.fake_fhir import FakeFhir

pytestmark = pytest.mark.anyio

PATIENT = {
    "given": "Asha",
    "family": "Verma",
    "birth_date": "1990-04-12",
    "gender": "female",
    "phone": "+91 98765 43210",
}


async def register(client: httpx.AsyncClient, desk: dict[str, str]) -> str:
    r = await client.post("/patients", json=PATIENT, headers=desk)
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


async def test_the_phone_number_never_goes_to_the_fhir_server(
    client: httpx.AsyncClient, desk: dict[str, str], fhir: FakeFhir
) -> None:
    await register(client, desk)
    assert "98765" not in str(fhir.sent)
    assert "telecom" not in fhir.sent[0]


async def test_the_phone_number_is_encrypted_in_the_database(
    client: httpx.AsyncClient, desk: dict[str, str]
) -> None:
    await register(client, desk)
    (stored,) = (await raw("select phone from patient_contacts"))[0]
    assert "98765" not in str(stored)


async def test_notes_are_encrypted_at_rest_and_readable_through_the_api(
    client: httpx.AsyncClient, desk: dict[str, str], doctor: dict[str, str]
) -> None:
    pid = await register(client, desk)
    text = "Reports chest tightness on stairs, no prior history"
    assert (
        await client.post(f"/patients/{pid}/notes", json={"body": text}, headers=doctor)
    ).status_code == 201

    (stored,) = (await raw("select body from intake_notes"))[0]
    assert "chest" not in str(stored)
    notes = (await client.get(f"/patients/{pid}/notes", headers=doctor)).json()
    assert [n["body"] for n in notes] == [text]


async def test_audit_rows_say_who_and_what_but_hold_no_patient_details(
    client: httpx.AsyncClient,
    desk: dict[str, str],
    doctor: dict[str, str],
    admin: dict[str, str],
) -> None:
    pid = await register(client, desk)
    await client.get(f"/patients/{pid}", headers=doctor)

    entries = (await client.get("/audit", headers=admin)).json()
    reads = [e for e in entries if e["action"] == "read" and e["resource"] == "patient"]
    assert [e["resource_id"] for e in reads] == [pid]
    assert reads[0]["user_id"] is not None
    everything = str(entries)
    assert "Verma" not in everything
    assert "98765" not in everything


async def test_reading_a_patient_that_does_not_exist_is_a_404_and_is_logged(
    client: httpx.AsyncClient, doctor: dict[str, str], admin: dict[str, str]
) -> None:
    assert (await client.get("/patients/999", headers=doctor)).status_code == 404
    entries = (await client.get("/audit", headers=admin)).json()
    assert any(e["outcome"] == "not_found" and e["resource_id"] == "999" for e in entries)


async def test_ids_that_could_reach_other_urls_are_refused(
    client: httpx.AsyncClient, doctor: dict[str, str]
) -> None:
    r = await client.get("/patients/..%2F..%2Fmetadata", headers=doctor)
    assert r.status_code in (404, 422)
    assert (await client.get("/patients/a%3Fb", headers=doctor)).status_code in (404, 422)


async def test_search_lists_only_patients_this_app_created(
    client: httpx.AsyncClient, desk: dict[str, str], fhir: FakeFhir
) -> None:
    # Someone else's record on the same shared server.
    fhir.patients["500"] = {
        "resourceType": "Patient",
        "id": "500",
        "name": [{"family": "Verma", "given": ["Stranger"]}],
    }
    mine = await register(client, desk)
    found = (await client.get("/patients?family=Verma", headers=desk)).json()
    assert [p["id"] for p in found] == [mine]


@pytest.mark.parametrize(
    "change",
    [
        {"birth_date": (date.today() + timedelta(days=1)).isoformat()},
        {"given": ""},
        {"gender": "banana"},
        {"phone": "call me"},
    ],
)
async def test_bad_patient_data_is_rejected(
    client: httpx.AsyncClient, desk: dict[str, str], fhir: FakeFhir, change: dict[str, str]
) -> None:
    r = await client.post("/patients", json={**PATIENT, **change}, headers=desk)
    assert r.status_code == 422
    assert fhir.sent == []


async def test_a_fhir_outage_is_a_502_not_a_crash(
    client: httpx.AsyncClient, desk: dict[str, str], fhir: FakeFhir
) -> None:
    fhir.down = True
    r = await client.post("/patients", json=PATIENT, headers=desk)
    assert r.status_code == 502
