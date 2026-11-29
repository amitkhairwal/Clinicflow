"""Reads an HL7 v2 ADT message (patient admit, register or update) into plain values.

HL7 v2 is the pipe-delimited format most hospital systems still send. A message is a list of
segments, one per line, each split into fields by | and into components by ^. For example:

    MSH|^~\\&|EPIC|MERCY|CLINICFLOW|CLINIC|20261201101500||ADT^A01|MSG0001|P|2.5
    PID|1||MRN123^^^MERCY^MR||Rivera^Sam||19850203|M

The field numbers below follow the HL7 v2.5 standard (MSH-9 is the message type, PID-5 the name).
Anything that is wrong with the message raises Rejected, with a reason that never repeats
patient details.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone

import hl7

EVENTS = {"A01": "admit", "A04": "register", "A08": "update"}
SEX = {"M": "male", "F": "female", "O": "other", "A": "other", "U": "unknown", "N": "unknown"}
# PV1-2 patient class to the FHIR Encounter class code.
CLASS = {"I": "IMP", "O": "AMB", "E": "EMER"}
MAX_BYTES = 64 * 1024


class Rejected(Exception):
    """The message cannot be used and sending it again unchanged will not help."""


@dataclass
class Adt:
    control_id: str
    event: str
    sending_app: str
    sending_facility: str
    mrn: str
    family: str
    given: str
    birth_date: date
    gender: str
    phone: str | None
    visit_class: str | None  # FHIR code, or None when the message has no PV1
    visit_number: str | None
    started: datetime | None


def parse_timestamp(text: str) -> datetime:
    """HL7 times: YYYY[MM[DD[HH[MM[SS]]]]] with an optional +ZZZZ. No offset is read as UTC."""
    offset = UTC
    if len(text) > 8 and text[-5] in "+-" and text[-4:].isdigit():
        sign = 1 if text[-5] == "+" else -1
        offset = timezone(sign * timedelta(hours=int(text[-4:-2]), minutes=int(text[-2:])))
        text = text[:-5]
    for length, pattern in ((14, "%Y%m%d%H%M%S"), (12, "%Y%m%d%H%M"), (8, "%Y%m%d")):
        if len(text) == length and text.isdigit():
            return datetime.strptime(text, pattern).replace(tzinfo=offset)
    raise Rejected("A date or time is not in HL7 format")


def parse(raw: bytes) -> Adt:
    if len(raw) > MAX_BYTES:
        raise Rejected("Message is too large")
    text = raw.decode("utf-8", errors="replace").strip()
    # Segments end with a carriage return. Files and HTTP bodies often use newlines instead.
    text = text.replace("\r\n", "\r").replace("\n", "\r")
    try:
        message = hl7.parse(text)
    except hl7.ParseException as e:
        raise Rejected("Not an HL7 v2 message") from e

    def field(segment: str, number: int, component: int = 1) -> str:
        try:
            return str(message.extract_field(segment, 1, number, 1, component)).strip()
        except (KeyError, IndexError):
            return ""

    event = field("MSH", 9, 2)
    if field("MSH", 9, 1) != "ADT" or event not in EVENTS:
        raise Rejected("Only ADT A01, A04 and A08 messages are handled")
    control_id = field("MSH", 10)
    if not control_id:
        raise Rejected("MSH-10, the message control id, is missing")

    mrn = field("PID", 3, 1)
    family, given = field("PID", 5, 1), field("PID", 5, 2)
    if not (mrn and family):
        raise Rejected("PID-3 (patient id) and PID-5 (name) are required")
    sex = field("PID", 8)
    if sex not in SEX:
        raise Rejected("PID-8 (sex) is missing or not one of M, F, O, U, A, N")
    try:
        birth = parse_timestamp(field("PID", 7)).date()
    except Rejected as e:
        raise Rejected("PID-7 (date of birth) is missing or not an HL7 date") from e
    if birth > date.today():
        raise Rejected("PID-7 (date of birth) is in the future")

    visit_class = visit_number = started = None
    if field("PV1", 2):
        visit_class = CLASS.get(field("PV1", 2))
        if visit_class is None:
            raise Rejected("PV1-2 (patient class) is not one of I, O, E")
        visit_number = field("PV1", 19) or None
        when = field("PV1", 44) or field("EVN", 2) or field("MSH", 7)
        started = parse_timestamp(when) if when else None
    elif event == "A01":
        raise Rejected("An admit (A01) needs a PV1 segment")

    return Adt(
        control_id=control_id,
        event=event,
        sending_app=field("MSH", 3),
        sending_facility=field("MSH", 4),
        mrn=mrn,
        family=family,
        given=given,
        birth_date=birth,
        gender=SEX[sex],
        # XTN: component 1 is the number as a whole, 7 is the local part when it is split up.
        phone=(field("PID", 13, 1) or field("PID", 13, 7)) or None,
        visit_class=visit_class,
        visit_number=visit_number,
        started=started,
    )


def ack(code: str, control_id: str, text: str, event: str = "A01") -> str:
    """The reply a sending system expects. AA accepted, AE try again later, AR rejected."""
    stamp = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    return (
        f"MSH|^~\\&|CLINICFLOW|CLINICFLOW|||{stamp}||ACK^{event}|ACK{stamp}|P|2.5\r"
        f"MSA|{code}|{control_id}|{text}\r"
    )
