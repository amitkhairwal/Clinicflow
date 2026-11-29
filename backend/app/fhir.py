"""A small client for the parts of FHIR R4 this app uses: Patient and Appointment."""

import uuid
from datetime import date
from typing import Any

import httpx
from fastapi import HTTPException, Request

from app.config import settings
from app.hl7adt import Adt
from app.schemas import AppointmentIn, AppointmentOut, PatientIn, PatientOut

JSON = "application/fhir+json"


class FhirClient:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http

    async def _call(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        headers = {"Accept": JSON, **kwargs.pop("headers", {})}
        try:
            response = await self.http.request(
                method, f"{settings.fhir_base}{path}", headers=headers, **kwargs
            )
        except httpx.HTTPError as e:
            raise HTTPException(502, "The FHIR server did not answer") from e
        if response.status_code in (404, 410):
            raise HTTPException(404, "Not found")
        if response.status_code >= 400:
            # FHIR sends back an OperationOutcome. Its text can echo what we sent, so keep it out.
            raise HTTPException(
                502, f"The FHIR server refused the request ({response.status_code})"
            )
        body: dict[str, Any] = response.json()
        return body

    # patients

    async def create_patient(self, data: PatientIn) -> PatientOut:
        resource = patient_resource(
            uuid.uuid4().hex[:12], data.given, data.family, data.birth_date, data.gender
        )
        made = await self._call("POST", "/Patient", json=resource, headers={"Content-Type": JSON})
        return patient_out(made)

    async def get_patient(self, patient_id: str) -> PatientOut:
        found = await self._call("GET", f"/Patient/{patient_id}")
        return patient_out(found)

    async def search_patients(self, family: str | None = None) -> list[PatientOut]:
        # "system|" matches any patient carrying our MRN system, so we only list our own.
        params = {"identifier": f"{settings.mrn_system}|", "_count": "50"}
        if family:
            params["family"] = family
        bundle = await self._call("GET", "/Patient", params=params)
        return [patient_out(e["resource"]) for e in bundle.get("entry", [])]

    async def upsert_patient(self, adt: Adt) -> tuple[PatientOut, bool]:
        """Create the patient, or update the one that already has this MRN. True if created."""
        resource = patient_resource(adt.mrn, adt.given, adt.family, adt.birth_date, adt.gender)
        key = f"{settings.mrn_system}|{adt.mrn}"
        found = await self._call("GET", "/Patient", params={"identifier": key, "_count": "1"})
        if found.get("entry"):
            existing = found["entry"][0]["resource"]["id"]
            resource["id"] = existing
            updated = await self._call(
                "PUT", f"/Patient/{existing}", json=resource, headers={"Content-Type": JSON}
            )
            return patient_out(updated), False
        # If-None-Exist: two copies of one message arriving together still make one patient.
        made = await self._call(
            "POST",
            "/Patient",
            json=resource,
            headers={"Content-Type": JSON, "If-None-Exist": f"identifier={key}"},
        )
        return patient_out(made), True

    async def ensure_encounter(self, patient_id: str, adt: Adt) -> bool:
        """Record the visit unless one with this visit number is already there. True if created."""
        if adt.visit_number:
            key = f"{settings.visit_system}|{adt.visit_number}"
            found = await self._call("GET", "/Encounter", params={"identifier": key, "_count": "1"})
            if found.get("entry"):
                return False
        resource: dict[str, Any] = {
            "resourceType": "Encounter",
            "status": "in-progress",
            "class": {
                "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                "code": adt.visit_class,
            },
            "subject": {"reference": f"Patient/{patient_id}"},
        }
        if adt.visit_number:
            resource["identifier"] = [{"system": settings.visit_system, "value": adt.visit_number}]
        if adt.started:
            resource["period"] = {"start": adt.started.isoformat()}
        await self._call("POST", "/Encounter", json=resource, headers={"Content-Type": JSON})
        return True

    # appointments

    async def create_appointment(self, data: AppointmentIn) -> AppointmentOut:
        resource: dict[str, Any] = {
            "resourceType": "Appointment",
            "status": "booked",
            "start": data.start.isoformat(),
            "end": data.end.isoformat(),
            "participant": [
                {"actor": {"reference": f"Patient/{data.patient_id}"}, "status": "accepted"}
            ],
        }
        if data.reason:
            resource["reasonCode"] = [{"text": data.reason}]
        made = await self._call(
            "POST", "/Appointment", json=resource, headers={"Content-Type": JSON}
        )
        return appointment_out(made)

    async def get_appointment(self, appointment_id: str) -> AppointmentOut:
        return appointment_out(await self._call("GET", f"/Appointment/{appointment_id}"))

    async def search_appointments(self, patient_id: str) -> list[AppointmentOut]:
        bundle = await self._call(
            "GET", "/Appointment", params={"patient": patient_id, "_count": "50"}
        )
        return [appointment_out(e["resource"]) for e in bundle.get("entry", [])]


def patient_resource(mrn: str, given: str, family: str, birth: date, gender: str) -> dict[str, Any]:
    return {
        "resourceType": "Patient",
        "identifier": [{"system": settings.mrn_system, "value": mrn}],
        "name": [{"family": family, "given": [given] if given else []}],
        "gender": gender,
        "birthDate": birth.isoformat(),
    }


def patient_out(resource: dict[str, Any]) -> PatientOut:
    name = (resource.get("name") or [{}])[0]
    mrn = next(
        (
            i.get("value")
            for i in resource.get("identifier", [])
            if i.get("system") == settings.mrn_system
        ),
        None,
    )
    return PatientOut(
        id=resource["id"],
        mrn=mrn,
        given=" ".join(name.get("given", [])),
        family=name.get("family", ""),
        birth_date=resource.get("birthDate"),
        gender=resource.get("gender"),
    )


def appointment_out(resource: dict[str, Any]) -> AppointmentOut:
    patient_id = None
    for p in resource.get("participant", []):
        ref = p.get("actor", {}).get("reference", "")
        if ref.startswith("Patient/"):
            patient_id = ref.removeprefix("Patient/")
    reasons = resource.get("reasonCode") or [{}]
    return AppointmentOut(
        id=resource["id"],
        patient_id=patient_id,
        start=resource.get("start"),
        end=resource.get("end"),
        status=resource.get("status", "unknown"),
        reason=reasons[0].get("text"),
    )


def get_fhir(request: Request) -> FhirClient:
    return FhirClient(request.app.state.http)


def get_http(request: Request) -> httpx.AsyncClient:
    return request.app.state.http  # type: ignore[no-any-return]
