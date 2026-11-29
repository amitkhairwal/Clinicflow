"""A stand-in for a SMART on FHIR server: discovery, the token endpoint and a patient chart."""

import json
from urllib.parse import parse_qs

import httpx

ISS = "https://launch.smarthealthit.org/v/r4/fhir"
AUTH = "https://launch.smarthealthit.org/v/r4/auth"
TOKEN = "tok-secret-123"


class FakeSmart:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.token_forms: list[dict[str, str]] = []
        self.pkce = True
        self.give_patient = True
        self.reject_token = False  # the FHIR calls answer 401, as if the token had been revoked

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path

        if path.endswith("/.well-known/smart-configuration"):
            return httpx.Response(
                200,
                json={
                    "authorization_endpoint": f"{AUTH}/authorize",
                    "token_endpoint": f"{AUTH}/token",
                    "code_challenge_methods_supported": ["S256"] if self.pkce else [],
                },
            )

        if path.endswith("/auth/token"):
            form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
            self.token_forms.append(form)
            if form.get("code") != "good-code":
                return httpx.Response(400, json={"error": "invalid_grant"})
            body = {
                "access_token": TOKEN,
                "scope": "launch patient/Patient.read",
                "expires_in": 3600,
            }
            if self.give_patient:
                body["patient"] = "p1"
            return httpx.Response(200, json=body)

        if request.headers.get("authorization") != f"Bearer {TOKEN}" or self.reject_token:
            return httpx.Response(401, json={})

        if path.endswith("/Patient/p1"):
            return httpx.Response(
                200,
                json={
                    "resourceType": "Patient",
                    "id": "p1",
                    "identifier": [{"value": "MRN-99"}],
                    "name": [{"family": "Rivera", "given": ["Sam"]}],
                    "birthDate": "1985-02-03",
                    "gender": "male",
                    "telecom": [{"system": "phone", "value": "555-0100"}],
                },
            )
        if path.endswith("/Appointment"):
            appointment = {
                "resourceType": "Appointment",
                "id": "a1",
                "status": "booked",
                "start": "2026-12-02T09:00:00Z",
                "end": "2026-12-02T09:30:00Z",
                "participant": [{"actor": {"reference": "Patient/p1"}, "status": "accepted"}],
            }
            return httpx.Response(200, json={"entry": [{"resource": appointment}]})
        return httpx.Response(404, json=json.loads("{}"))
