from datetime import UTC, datetime

import httpx
import pytest

from app.hl7adt import Rejected, parse_timestamp
from tests.conftest import raw
from tests.fake_fhir import FakeFhir

pytestmark = pytest.mark.anyio

MSH = "MSH|^~\\&|EPIC|MERCY|CLINICFLOW|CLINIC|20261201101500||{type}|{ctrl}|P|2.5"
PID = "PID|1||{mrn}^^^MERCY^MR||{family}^{given}||{dob}|{sex}|||12 Oak St||5550100"


def pv1(klass: str = "I", visit: str = "V0001", admit: str = "20261201100000") -> str:
    fields = [""] * 44  # PV1-N is fields[N - 1]
    fields[0], fields[1], fields[18], fields[43] = "1", klass, visit, admit
    return "PV1|" + "|".join(fields)


def adt(
    event: str = "A01",
    ctrl: str = "MSG0001",
    mrn: str = "MRN123",
    family: str = "Rivera",
    given: str = "Sam",
    dob: str = "19850203",
    sex: str = "M",
    visit: str | None = None,
) -> str:
    parts = [
        MSH.format(type=f"ADT^{event}", ctrl=ctrl),
        f"EVN|{event}|20261201101500",
        PID.format(mrn=mrn, family=family, given=given, dob=dob, sex=sex),
    ]
    if event == "A01" if visit is None else visit:
        parts.append(pv1())
    return "\r".join(parts)


async def send(client: httpx.AsyncClient, headers: dict[str, str], message: str) -> httpx.Response:
    return await client.post("/hl7/adt", content=message.encode(), headers=headers)


def ack_code(r: httpx.Response) -> str:
    msa = next(s for s in r.text.split("\r") if s.startswith("MSA"))
    return msa.split("|")[1]


async def test_an_admit_creates_the_patient_and_the_visit(
    client: httpx.AsyncClient, interface: dict[str, str], fhir: FakeFhir
) -> None:
    r = await send(client, interface, adt("A01"))
    assert (r.status_code, ack_code(r)) == (200, "AA")
    assert "MSA|AA|MSG0001|Created" in r.text

    (patient,) = fhir.patients.values()
    assert patient["name"] == [{"family": "Rivera", "given": ["Sam"]}]
    assert (patient["birthDate"], patient["gender"]) == ("1985-02-03", "male")
    assert patient["identifier"][0]["value"] == "MRN123"

    (visit,) = fhir.encounters.values()
    assert visit["class"]["code"] == "IMP"
    assert visit["status"] == "in-progress"
    assert visit["subject"]["reference"] == f"Patient/{patient['id']}"
    assert visit["period"]["start"] == "2026-12-01T10:00:00+00:00"
    assert visit["identifier"][0]["value"] == "V0001"


async def test_the_phone_number_is_kept_here_encrypted_and_not_sent_to_fhir(
    client: httpx.AsyncClient, interface: dict[str, str], fhir: FakeFhir
) -> None:
    await send(client, interface, adt("A01"))
    assert "5550100" not in str(fhir.sent)
    (stored,) = (await raw("select phone from patient_contacts"))[0]
    assert "5550100" not in str(stored)


async def test_the_same_message_twice_is_applied_once(
    client: httpx.AsyncClient, interface: dict[str, str], fhir: FakeFhir
) -> None:
    first = await send(client, interface, adt("A01"))
    again = await send(client, interface, adt("A01"))
    assert (ack_code(first), ack_code(again)) == ("AA", "AA")
    assert "Duplicate" in again.text
    assert len(fhir.patients) == 1
    assert len(fhir.encounters) == 1


async def test_a_second_admit_for_the_same_visit_does_not_add_another(
    client: httpx.AsyncClient, interface: dict[str, str], fhir: FakeFhir
) -> None:
    await send(client, interface, adt("A01", ctrl="MSG1"))
    await send(client, interface, adt("A01", ctrl="MSG2"))  # new message id, same visit number
    assert len(fhir.encounters) == 1


async def test_register_and_update_change_the_existing_patient_instead_of_adding_one(
    client: httpx.AsyncClient, interface: dict[str, str], fhir: FakeFhir
) -> None:
    await send(client, interface, adt("A04", ctrl="M1"))
    r = await send(client, interface, adt("A08", ctrl="M2", family="Rivera-Cole"))
    assert "Updated" in r.text
    (patient,) = fhir.patients.values()
    assert patient["name"][0]["family"] == "Rivera-Cole"
    assert fhir.encounters == {}  # only an admit opens a visit


async def test_newlines_work_as_well_as_carriage_returns(
    client: httpx.AsyncClient, interface: dict[str, str]
) -> None:
    r = await send(client, interface, adt("A01").replace("\r", "\n"))
    assert ack_code(r) == "AA"


async def test_a_patient_from_hl7_shows_up_in_the_patient_list(
    client: httpx.AsyncClient, interface: dict[str, str], desk: dict[str, str]
) -> None:
    await send(client, interface, adt("A04"))
    found = (await client.get("/patients?family=Rivera", headers=desk)).json()
    assert [p["given"] for p in found] == ["Sam"]


BAD = {
    "not hl7 at all": "hello",
    "wrong message type": adt("A01").replace("ADT^A01", "ORU^R01"),
    "unsupported ADT event": adt("A01").replace("ADT^A01", "ADT^A03"),
    "no control id": adt("A01", ctrl=""),
    "no patient id": adt("A04", mrn=""),
    "no name": adt("A04", family=""),
    "bad sex code": adt("A04", sex="X"),
    "birth date not a date": adt("A04", dob="1985-02-03"),
    "birth date in the future": adt("A04", dob="29990101"),
    "admit without visit": adt("A01").rsplit("\r", 1)[0],
    "unknown patient class": adt("A01").replace("PV1|1|I|", "PV1|1|Z|"),
}


@pytest.mark.parametrize("message", list(BAD.values()), ids=list(BAD))
async def test_a_bad_message_is_rejected_with_an_ar_and_changes_nothing(
    client: httpx.AsyncClient, interface: dict[str, str], fhir: FakeFhir, message: str
) -> None:
    r = await send(client, interface, message)
    assert (r.status_code, ack_code(r)) == (422, "AR")
    assert fhir.sent == []


@pytest.mark.parametrize(
    "message",
    [
        adt("A04", family="Zxqvbn", given="Qwerty", sex="X"),  # a field that is wrong
        "Zxqvbn Qwerty 19850203 is not an HL7 message",  # a body that is not HL7 at all
    ],
    ids=["bad field", "not hl7"],
)
async def test_a_rejection_never_repeats_patient_details(
    client: httpx.AsyncClient, interface: dict[str, str], message: str
) -> None:
    r = await send(client, interface, message)
    assert r.status_code == 422
    assert "Zxqvbn" not in r.text
    assert "Qwerty" not in r.text


async def test_an_oversized_message_is_rejected(
    client: httpx.AsyncClient, interface: dict[str, str]
) -> None:
    r = await send(client, interface, adt("A04") + "\rNTE|1||" + "x" * 70_000)
    assert r.status_code == 422


async def test_when_fhir_is_down_the_reply_says_try_again_and_a_resend_works(
    client: httpx.AsyncClient, interface: dict[str, str], fhir: FakeFhir
) -> None:
    fhir.down = True
    down = await send(client, interface, adt("A01"))
    assert (down.status_code, ack_code(down)) == (502, "AE")

    fhir.down = False
    again = await send(client, interface, adt("A01"))
    assert (again.status_code, ack_code(again)) == (200, "AA")
    assert "Created" in again.text  # the failed attempt was not counted as done


async def test_only_the_interface_role_may_send_messages(
    client: httpx.AsyncClient,
    desk: dict[str, str],
    doctor: dict[str, str],
    admin: dict[str, str],
    fhir: FakeFhir,
) -> None:
    for who in (desk, doctor, admin):
        assert (await send(client, who, adt("A01"))).status_code == 403
    assert (await client.post("/hl7/adt", content=adt("A01").encode())).status_code == 401
    assert fhir.sent == []


async def test_the_interface_account_cannot_read_charts(
    client: httpx.AsyncClient, interface: dict[str, str]
) -> None:
    assert (await client.get("/patients", headers=interface)).status_code == 403


async def test_messages_are_audited_by_id_not_by_content(
    client: httpx.AsyncClient,
    interface: dict[str, str],
    admin: dict[str, str],
    fhir: FakeFhir,
) -> None:
    await send(client, interface, adt("A01"))
    await send(client, interface, "hello")

    entries = (await client.get("/audit", headers=admin)).json()
    pid = next(iter(fhir.patients))
    assert any(e["action"] == "hl7_A01" and e["resource_id"] == pid for e in entries)
    assert any(e["outcome"] == "rejected" for e in entries)
    assert "Rivera" not in str(entries)


def test_hl7_times_read_with_and_without_an_offset() -> None:
    assert parse_timestamp("20261201101500") == datetime(2026, 12, 1, 10, 15, tzinfo=UTC)
    assert parse_timestamp("20261201") == datetime(2026, 12, 1, tzinfo=UTC)
    ist = parse_timestamp("202612011015+0530")
    assert ist.utcoffset().total_seconds() == 5.5 * 3600  # type: ignore[union-attr]
    assert ist.astimezone(UTC) == datetime(2026, 12, 1, 4, 45, tzinfo=UTC)
    with pytest.raises(Rejected):
        parse_timestamp("2026-12-01")
