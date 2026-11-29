from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from app import logsafe
from app.db import create_tables
from app.routers import appointments, audit_log, auth, hl7, notes, patients, smart


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    await create_tables()
    async with httpx.AsyncClient(timeout=15) as http:
        app.state.http = http
        yield


logsafe.install()

app = FastAPI(
    title="ClinicFlow",
    version="0.1.0",
    description=(
        "Patient intake and appointments. Patients and appointments live on a FHIR R4 server. "
        "Staff accounts, the audit log, phone numbers and intake notes live here, and the "
        "last two are encrypted. Use fake data only."
    ),
    lifespan=lifespan,
)

for router in (
    auth.router,
    patients.router,
    appointments.router,
    notes.router,
    audit_log.router,
    smart.router,
    hl7.router,
):
    app.include_router(router)


@app.get("/healthz", tags=["ops"])
async def healthz() -> dict[str, str]:
    return {"status": "ok"}
