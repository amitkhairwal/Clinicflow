from fastapi import APIRouter, Depends, Request
from sqlalchemy import select

from app import audit
from app.db import SessionDep
from app.deps import FhirId, require
from app.fhir import FhirClient, get_fhir
from app.models import IntakeNote, User
from app.schemas import NoteIn, NoteOut

router = APIRouter(prefix="/patients/{patient_id}/notes", tags=["notes"])

Clinician = require("clinician")


def note_out(note: IntakeNote) -> NoteOut:
    return NoteOut(id=note.id, author_id=note.author_id, body=note.body, created_at=note.created_at)


@router.post("", status_code=201)
async def add_note(
    patient_id: FhirId,
    body: NoteIn,
    request: Request,
    session: SessionDep,
    user: User = Depends(Clinician),  # noqa: B008
    fhir: FhirClient = Depends(get_fhir),  # noqa: B008
) -> NoteOut:
    await fhir.get_patient(patient_id)
    note = IntakeNote(fhir_patient_id=patient_id, author_id=user.id, body=body.body)
    session.add(note)
    await session.commit()
    await audit.record(session, request, user, "create", "note", str(note.id))
    return note_out(note)


@router.get("")
async def list_notes(
    patient_id: FhirId,
    request: Request,
    session: SessionDep,
    user: User = Depends(Clinician),  # noqa: B008
) -> list[NoteOut]:
    rows = await session.scalars(
        select(IntakeNote)
        .where(IntakeNote.fhir_patient_id == patient_id)
        .order_by(IntakeNote.id.desc())
    )
    await audit.record(session, request, user, "read", "note", patient_id)
    return [note_out(n) for n in rows]
