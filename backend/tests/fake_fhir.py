"""An in-memory stand-in for a FHIR server, answering the few calls ClinicFlow makes."""

import json
import re

import httpx


class FakeFhir:
    def __init__(self) -> None:
        self.patients: dict[str, dict] = {}
        self.appointments: dict[str, dict] = {}
        self.encounters: dict[str, dict] = {}
        self.sent: list[dict] = []  # every body we were sent, to check what leaves the app
        self.down = False
        self._next = 0

    def _id(self) -> str:
        self._next += 1
        return str(self._next)

    def handle(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("connection refused")
        path = request.url.path.removeprefix("/baseR4")
        params = dict(request.url.params)

        stores = {
            "/Patient": self.patients,
            "/Appointment": self.appointments,
            "/Encounter": self.encounters,
        }

        if request.method == "POST" and path in stores:
            body = json.loads(request.content)
            self.sent.append(body)
            body["id"] = self._id()
            stores[path][body["id"]] = body
            return httpx.Response(201, json=body)

        if request.method == "PUT" and re.fullmatch(r"/Patient/[A-Za-z0-9.\-]+", path):
            body = json.loads(request.content)
            self.sent.append(body)
            self.patients[path.rsplit("/", 1)[1]] = body
            return httpx.Response(200, json=body)

        match = re.fullmatch(r"/(Patient|Appointment)/([A-Za-z0-9.\-]+)", path)
        if request.method == "GET" and match:
            store = self.patients if match[1] == "Patient" else self.appointments
            found = store.get(match[2])
            return httpx.Response(200, json=found) if found else httpx.Response(404, json={})

        if request.method == "GET" and path in ("/Patient", "/Encounter"):
            system, _, value = params["identifier"].partition("|")
            hits = [
                r
                for r in stores[path].values()
                if any(
                    i.get("system") == system and (not value or i.get("value") == value)
                    for i in r.get("identifier", [])
                )
                and (not params.get("family") or r["name"][0]["family"] == params["family"])
            ]
            return httpx.Response(200, json=bundle(hits))

        if request.method == "GET" and path == "/Appointment":
            ref = f"Patient/{params['patient']}"
            hits = [
                a
                for a in self.appointments.values()
                if any(p["actor"]["reference"] == ref for p in a["participant"])
            ]
            return httpx.Response(200, json=bundle(hits))

        return httpx.Response(400, json={})


def bundle(resources: list[dict]) -> dict:
    return {"resourceType": "Bundle", "entry": [{"resource": r} for r in resources]}
