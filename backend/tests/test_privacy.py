import logging

import httpx
import pytest

from app.logsafe import DropQueryString
from tests.fake_fhir import FakeFhir
from tests.test_hl7 import adt

pytestmark = pytest.mark.anyio

SECRETS = ["Zxqvbn", "Qwertyuiop", "90909 90909", "Qwertynote"]
PATIENT = {
    "given": "Qwertyuiop",
    "family": "Zxqvbn",
    "birth_date": "1990-04-12",
    "gender": "female",
    "phone": "+91 90909 90909",
}


async def test_nothing_that_identifies_a_patient_reaches_the_logs(
    client: httpx.AsyncClient,
    desk: dict[str, str],
    doctor: dict[str, str],
    interface: dict[str, str],
    fhir: FakeFhir,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)

    made = await client.post("/patients", json=PATIENT, headers=desk)
    pid = made.json()["id"]
    await client.get("/patients?family=Zxqvbn", headers=desk)
    await client.get(f"/patients/{pid}", headers=doctor)
    await client.post(f"/patients/{pid}/notes", json={"body": "Qwertynote"}, headers=doctor)
    await client.post(
        "/patients", json={**PATIENT, "birth_date": "2999-01-01"}, headers=desk
    )  # 422
    await client.post(
        "/hl7/adt",
        content=adt("A01", family="Zxqvbn", given="Qwertyuiop").encode(),
        headers=interface,
    )
    fhir.down = True
    await client.get("/patients?family=Zxqvbn", headers=desk)  # a failure path as well

    assert caplog.records, "the test saw no log lines at all, so it proves nothing"
    for secret in SECRETS:
        assert secret not in caplog.text, f"{secret!r} reached the logs"


def test_the_access_log_filter_cuts_the_query_string() -> None:
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        "",
        0,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:5000", "GET", "/patients?family=Zxqvbn", "1.1", 200),
        None,
    )
    assert DropQueryString().filter(record)
    line = record.getMessage()
    assert "/patients " in line
    assert "Zxqvbn" not in line


async def test_the_front_desk_sees_a_phone_number_and_a_clinician_does_not(
    client: httpx.AsyncClient, desk: dict[str, str], doctor: dict[str, str]
) -> None:
    pid = (await client.post("/patients", json=PATIENT, headers=desk)).json()["id"]
    assert (await client.get(f"/patients/{pid}", headers=desk)).json()["phone"] == "+91 90909 90909"
    assert (await client.get(f"/patients/{pid}", headers=doctor)).json()["phone"] is None
