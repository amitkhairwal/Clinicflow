"""SMART on FHIR: sign in through an EHR's own OAuth2 server and read the patient it launched.

The flow is the standard authorization-code flow with PKCE. The EHR's access token is kept on the
server. The browser only ever holds a random session id.

    GET /smart/launch    start. An EHR opens this with ?iss=...&launch=...
                         Opened without them, it starts a standalone launch.
    GET /smart/callback  the EHR sends the browser back here with a code.
    GET /smart/session   the launched patient and their appointments, read with the EHR's token.
"""

import base64
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, select

from app import audit
from app.config import settings
from app.db import SessionDep
from app.fhir import appointment_out, get_http
from app.models import SmartPending, SmartSession
from app.schemas import SmartChart, SmartPatient

router = APIRouter(prefix="/smart", tags=["smart on fhir"])

Http = Annotated[httpx.AsyncClient, Depends(get_http)]

PENDING_MINUTES = 10
EHR_SCOPES = "launch openid fhirUser patient/Patient.read patient/Appointment.read"
STANDALONE_SCOPES = "launch/patient openid fhirUser patient/Patient.read patient/Appointment.read"


def pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def allowed_issuer(iss: str | None) -> str:
    issuer = (iss or settings.smart_issuer_list[0]).rstrip("/")
    if issuer not in settings.smart_issuer_list:
        raise HTTPException(400, "That FHIR server is not on this app's list of allowed servers")
    return issuer


async def get_json(http: httpx.AsyncClient, method: str, url: str, **kwargs: Any) -> Any:
    try:
        response = await http.request(method, url, **kwargs)
    except httpx.HTTPError as e:
        raise HTTPException(502, "The EHR did not answer") from e
    if response.status_code in (401, 403):
        raise HTTPException(401, "The EHR refused the token. Launch again")
    if response.status_code >= 400:
        raise HTTPException(502, f"The EHR refused the request ({response.status_code})")
    return response.json()


@router.get("/launch")
async def launch(
    session: SessionDep, http: Http, iss: str | None = None, launch: str | None = None
) -> RedirectResponse:
    issuer = allowed_issuer(iss)
    config = await get_json(http, "GET", f"{issuer}/.well-known/smart-configuration")
    if "S256" not in config.get("code_challenge_methods_supported", []):
        raise HTTPException(502, "That server does not support PKCE, which this app requires")
    authorize, token = config["authorization_endpoint"], config["token_endpoint"]
    if not (authorize.startswith("https://") and token.startswith("https://")):
        raise HTTPException(502, "The server's sign-in addresses are not https")

    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    await session.execute(
        delete(SmartPending).where(
            SmartPending.created_at < datetime.now(UTC) - timedelta(minutes=PENDING_MINUTES)
        )
    )
    session.add(SmartPending(state=state, verifier=verifier, iss=issuer, token_endpoint=token))
    await session.commit()

    params = {
        "response_type": "code",
        "client_id": settings.smart_client_id,
        "redirect_uri": settings.smart_redirect_uri,
        "scope": EHR_SCOPES if launch else STANDALONE_SCOPES,
        "state": state,
        "aud": issuer,
        "code_challenge": pkce_challenge(verifier),
        "code_challenge_method": "S256",
    }
    if launch or settings.smart_standalone_launch:
        params["launch"] = launch or settings.smart_standalone_launch
    return RedirectResponse(f"{authorize}?{urlencode(params)}")


@router.get("/callback")
async def callback(
    request: Request,
    session: SessionDep,
    http: Http,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    pending = await session.get(SmartPending, state) if state else None
    if pending is not None:
        await session.delete(pending)  # one use only, even if what follows fails
        await session.commit()
    fresh = datetime.now(UTC) - timedelta(minutes=PENDING_MINUTES)
    if pending is None or pending.created_at.replace(tzinfo=UTC) < fresh:
        raise HTTPException(400, "This sign-in link is unknown, expired or already used")
    if error or not code:
        raise HTTPException(400, f"The EHR did not allow the sign-in ({error or 'no code'})")

    tokens = await get_json(
        http,
        "POST",
        pending.token_endpoint,
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": settings.smart_redirect_uri,
            "client_id": settings.smart_client_id,
            "code_verifier": pending.verifier,
        },
    )
    if not tokens.get("access_token") or not tokens.get("patient"):
        raise HTTPException(502, "The EHR sent no token, or launched no patient")

    sid = secrets.token_urlsafe(32)
    lifetime = int(tokens.get("expires_in", 900))
    session.add(
        SmartSession(
            id=sid,
            iss=pending.iss,
            access_token=tokens["access_token"],
            patient_id=str(tokens["patient"]),
            scope=tokens.get("scope", ""),
            expires_at=datetime.now(UTC) + timedelta(seconds=min(lifetime, 900)),
        )
    )
    await session.commit()
    await audit.record(session, request, None, "smart_login", "session", pending.iss)
    # In the fragment, so the id is not sent to any server or written to access logs.
    return RedirectResponse(f"{settings.app_url}/#smart={sid}")


async def current_smart(
    session: SessionDep, x_smart_session: Annotated[str | None, Header()] = None
) -> SmartSession:
    found = (
        await session.scalar(
            select(SmartSession).where(
                SmartSession.id == x_smart_session, SmartSession.expires_at > datetime.now(UTC)
            )
        )
        if x_smart_session
        else None
    )
    if found is None:
        raise HTTPException(401, "SMART session missing or expired. Launch again")
    return found


@router.get("/session")
async def chart(
    request: Request,
    session: SessionDep,
    http: Http,
    smart: Annotated[SmartSession, Depends(current_smart)],
) -> SmartChart:
    auth = {"Authorization": f"Bearer {smart.access_token}", "Accept": "application/fhir+json"}
    patient = await get_json(http, "GET", f"{smart.iss}/Patient/{smart.patient_id}", headers=auth)
    bundle = await get_json(
        http,
        "GET",
        f"{smart.iss}/Appointment",
        params={"patient": smart.patient_id, "_count": "20"},
        headers=auth,
    )
    await audit.record(session, request, None, "read", "smart_chart", smart.patient_id)
    name = (patient.get("name") or [{}])[0]
    return SmartChart(
        server=smart.iss,
        scope=smart.scope,
        # Only what a viewer needs. No identifiers, address or phone number.
        patient=SmartPatient(
            given=" ".join(name.get("given", [])),
            family=name.get("family", ""),
            birth_date=patient.get("birthDate"),
            gender=patient.get("gender"),
        ),
        appointments=[appointment_out(e["resource"]) for e in bundle.get("entry", [])],
    )


@router.delete("/session", status_code=204)
async def sign_out(
    session: SessionDep, smart: Annotated[SmartSession, Depends(current_smart)]
) -> None:
    await session.delete(smart)
    await session.commit()
