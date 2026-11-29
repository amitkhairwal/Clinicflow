"""Receives HL7 v2 ADT messages over HTTP and turns them into FHIR Patient and Encounter resources.

Sending systems expect an HL7 acknowledgement back, so the response body is an ACK message:

    200  AA  accepted (a repeat of an earlier message is accepted again and not applied twice)
    422  AR  rejected: the message is wrong. Fix it, do not just resend it
    502  AE  could not be applied right now (FHIR server down). Safe to resend later
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse

from app import audit, hl7adt
from app.db import SessionDep
from app.deps import require
from app.fhir import FhirClient, get_fhir
from app.models import Hl7Message, PatientContact, User

router = APIRouter(prefix="/hl7", tags=["hl7"])

CONTENT = "x-application/hl7-v2+er7"


def reply(
    status: int, code: str, control_id: str, text: str, event: str = "A01"
) -> PlainTextResponse:
    return PlainTextResponse(hl7adt.ack(code, control_id, text, event), status, media_type=CONTENT)


@router.post("/adt", response_class=PlainTextResponse)
async def receive_adt(
    request: Request,
    session: SessionDep,
    user: User = Depends(require("interface")),  # noqa: B008
    fhir: FhirClient = Depends(get_fhir),  # noqa: B008
) -> PlainTextResponse:
    try:
        adt = hl7adt.parse(await request.body())
    except hl7adt.Rejected as e:
        await audit.record(session, request, user, "hl7_adt", "message", outcome="rejected")
        return reply(422, "AR", "", str(e))

    if await session.get(Hl7Message, adt.control_id):
        return reply(200, "AA", adt.control_id, "Duplicate, already applied", adt.event)

    try:
        patient, created = await fhir.upsert_patient(adt)
        if adt.event == "A01" and adt.visit_class:
            await fhir.ensure_encounter(patient.id, adt)
    except HTTPException:
        await audit.record(session, request, user, "hl7_adt", "message", outcome="failed")
        return reply(
            502, "AE", adt.control_id, "Could not reach the FHIR server, try again", adt.event
        )

    if adt.phone:
        contact = await session.get(PatientContact, patient.id)
        if contact:
            contact.phone = adt.phone
        else:
            session.add(PatientContact(fhir_patient_id=patient.id, phone=adt.phone))
    session.add(Hl7Message(control_id=adt.control_id, event=adt.event, patient_id=patient.id))
    await session.commit()
    await audit.record(session, request, user, f"hl7_{adt.event}", "patient", patient.id)
    return reply(200, "AA", adt.control_id, "Created" if created else "Updated", adt.event)
