from fastapi import APIRouter, Depends, HTTPException, Request

from app import audit
from app.db import SessionDep
from app.deps import FhirId, require
from app.fhir import FhirClient, get_fhir
from app.models import User
from app.schemas import AppointmentIn, AppointmentOut

router = APIRouter(prefix="/appointments", tags=["appointments"])

Staff = require("front_desk", "clinician")


@router.post("", status_code=201)
async def book(
    body: AppointmentIn,
    request: Request,
    session: SessionDep,
    user: User = Depends(require("front_desk")),  # noqa: B008
    fhir: FhirClient = Depends(get_fhir),  # noqa: B008
) -> AppointmentOut:
    await fhir.get_patient(body.patient_id)  # 404 here if the patient does not exist
    booked = await fhir.create_appointment(body)
    await audit.record(session, request, user, "create", "appointment", booked.id)
    return booked


@router.get("")
async def list_for_patient(
    patient_id: FhirId | None,
    request: Request,
    session: SessionDep,
    user: User = Depends(Staff),  # noqa: B008
    fhir: FhirClient = Depends(get_fhir),  # noqa: B008
) -> list[AppointmentOut]:
    if patient_id is None:
        raise HTTPException(422, "patient_id is required")
    found = await fhir.search_appointments(patient_id)
    await audit.record(session, request, user, "search", "appointment", patient_id)
    return found


@router.get("/{appointment_id}")
async def get_appointment(
    appointment_id: FhirId,
    request: Request,
    session: SessionDep,
    user: User = Depends(Staff),  # noqa: B008
    fhir: FhirClient = Depends(get_fhir),  # noqa: B008
) -> AppointmentOut:
    found = await fhir.get_appointment(appointment_id)
    await audit.record(session, request, user, "read", "appointment", appointment_id)
    return found
