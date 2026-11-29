from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError

from app import audit
from app.db import SessionDep
from app.deps import FhirId, require
from app.fhir import FhirClient, get_fhir
from app.models import PatientContact, User
from app.schemas import PatientIn, PatientOut

router = APIRouter(prefix="/patients", tags=["patients"])

FrontDesk = require("front_desk")
Staff = require("front_desk", "clinician")


@router.post("", status_code=201)
async def create_patient(
    body: PatientIn,
    request: Request,
    session: SessionDep,
    user: User = Depends(FrontDesk),  # noqa: B008
    fhir: FhirClient = Depends(get_fhir),  # noqa: B008
) -> PatientOut:
    patient = await fhir.create_patient(body)
    if body.phone:
        session.add(PatientContact(fhir_patient_id=patient.id, phone=body.phone))
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
        patient.phone = body.phone
    await audit.record(session, request, user, "create", "patient", patient.id)
    return patient


@router.get("")
async def search_patients(
    request: Request,
    session: SessionDep,
    family: str | None = None,
    user: User = Depends(Staff),  # noqa: B008
    fhir: FhirClient = Depends(get_fhir),  # noqa: B008
) -> list[PatientOut]:
    found = await fhir.search_patients(family)
    await audit.record(session, request, user, "search", "patient")
    return found


@router.get("/{patient_id}")
async def get_patient(
    patient_id: FhirId,
    request: Request,
    session: SessionDep,
    user: User = Depends(Staff),  # noqa: B008
    fhir: FhirClient = Depends(get_fhir),  # noqa: B008
) -> PatientOut:
    try:
        patient = await fhir.get_patient(patient_id)
    except HTTPException as e:
        if e.status_code == 404:
            await audit.record(session, request, user, "read", "patient", patient_id, "not_found")
        raise
    # Minimum necessary: only the front desk has a reason to see a phone number.
    if user.role == "front_desk":
        contact = await session.get(PatientContact, patient_id)
        patient.phone = contact.phone if contact else None
    await audit.record(session, request, user, "read", "patient", patient_id)
    return patient
