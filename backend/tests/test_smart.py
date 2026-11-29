import base64
import hashlib
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.config import settings
from app.db import Session
from app.models import SmartSession
from tests.conftest import raw
from tests.fake_smart import ISS, TOKEN, FakeSmart

pytestmark = pytest.mark.anyio


def query(response: httpx.Response) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlparse(response.headers["location"]).query).items()}


async def sign_in(client: httpx.AsyncClient) -> tuple[str, dict[str, str]]:
    """Runs launch and callback. Returns the session id and the parameters sent to the EHR."""
    started = await client.get("/smart/launch")
    sent = query(started)
    done = await client.get(f"/smart/callback?code=good-code&state={sent['state']}")
    assert done.status_code == 307, done.text
    return done.headers["location"].split("#smart=")[1], sent


async def test_a_server_that_is_not_on_the_list_is_never_contacted(
    client: httpx.AsyncClient, smart: FakeSmart
) -> None:
    r = await client.get("/smart/launch?iss=https://evil.example/fhir")
    assert r.status_code == 400
    assert smart.requests == []


async def test_standalone_launch_sends_the_browser_to_the_ehr_with_pkce(
    client: httpx.AsyncClient, smart: FakeSmart
) -> None:
    r = await client.get("/smart/launch")
    assert r.status_code == 307
    assert r.headers["location"].startswith("https://launch.smarthealthit.org/v/r4/auth/authorize?")
    sent = query(r)
    assert sent["response_type"] == "code"
    assert sent["aud"] == ISS
    assert sent["code_challenge_method"] == "S256"
    assert "launch/patient" in sent["scope"]
    assert sent["state"] and sent["code_challenge"]


async def test_standalone_launch_sends_the_sandbox_options_string_unless_it_is_switched_off(
    client: httpx.AsyncClient, smart: FakeSmart, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert query(await client.get("/smart/launch"))["launch"] == "e30"
    monkeypatch.setattr(settings, "smart_standalone_launch", "")
    assert "launch" not in query(await client.get("/smart/launch"))


async def test_an_ehr_launch_passes_the_launch_context_on(
    client: httpx.AsyncClient, smart: FakeSmart
) -> None:
    r = await client.get(f"/smart/launch?iss={ISS}&launch=abc123")
    sent = query(r)
    assert sent["launch"] == "abc123"
    assert "launch/patient" not in sent["scope"]


async def test_a_server_without_pkce_is_refused(
    client: httpx.AsyncClient, smart: FakeSmart
) -> None:
    smart.pkce = False
    assert (await client.get("/smart/launch")).status_code == 502


async def test_the_full_flow_proves_the_pkce_secret_and_reads_the_chart(
    client: httpx.AsyncClient, smart: FakeSmart
) -> None:
    sid, sent = await sign_in(client)

    # The verifier sent to the token endpoint hashes to the challenge sent at the start.
    # Worked out here from the RFC 7636 rule, not with the app's own function.
    (form,) = smart.token_forms
    digest = hashlib.sha256(form["code_verifier"].encode()).digest()
    assert base64.urlsafe_b64encode(digest).rstrip(b"=").decode() == sent["code_challenge"]
    assert form["code"] == "good-code"

    chart = await client.get("/smart/session", headers={"X-Smart-Session": sid})
    assert chart.status_code == 200
    body = chart.json()
    assert (body["patient"]["given"], body["patient"]["family"]) == ("Sam", "Rivera")
    assert [a["id"] for a in body["appointments"]] == ["a1"]
    # The EHR was asked with its own token.
    fhir_calls = [r for r in smart.requests if r.url.path.endswith(("/Patient/p1", "/Appointment"))]
    assert {r.headers["authorization"] for r in fhir_calls} == {f"Bearer {TOKEN}"}


async def test_the_chart_leaves_out_what_a_viewer_does_not_need(
    client: httpx.AsyncClient, smart: FakeSmart
) -> None:
    sid, _ = await sign_in(client)
    shown = (await client.get("/smart/session", headers={"X-Smart-Session": sid})).text
    assert "MRN-99" not in shown
    assert "555-0100" not in shown
    assert TOKEN not in shown  # the browser never sees the EHR's token


async def test_the_ehr_token_is_encrypted_in_the_database(
    client: httpx.AsyncClient, smart: FakeSmart
) -> None:
    await sign_in(client)
    (stored,) = (await raw("select access_token from smart_sessions"))[0]
    assert TOKEN not in str(stored)


async def test_a_sign_in_link_works_once(client: httpx.AsyncClient, smart: FakeSmart) -> None:
    sent = query(await client.get("/smart/launch"))
    url = f"/smart/callback?code=good-code&state={sent['state']}"
    assert (await client.get(url)).status_code == 307
    assert (await client.get(url)).status_code == 400
    assert len(smart.token_forms) == 1


@pytest.mark.parametrize("url", ["/smart/callback?code=good-code&state=made-up", "/smart/callback"])
async def test_a_callback_with_an_unknown_state_is_refused(
    client: httpx.AsyncClient, smart: FakeSmart, url: str
) -> None:
    assert (await client.get(url)).status_code == 400
    assert smart.token_forms == []


async def test_an_error_from_the_ehr_ends_the_attempt(
    client: httpx.AsyncClient, smart: FakeSmart
) -> None:
    sent = query(await client.get("/smart/launch"))
    r = await client.get(f"/smart/callback?error=access_denied&state={sent['state']}")
    assert r.status_code == 400
    assert (
        await client.get(f"/smart/callback?code=good-code&state={sent['state']}")
    ).status_code == 400


async def test_a_code_the_ehr_rejects_gives_no_session(
    client: httpx.AsyncClient, smart: FakeSmart
) -> None:
    sent = query(await client.get("/smart/launch"))
    r = await client.get(f"/smart/callback?code=wrong&state={sent['state']}")
    assert r.status_code == 502
    assert await raw("select id from smart_sessions") == []


async def test_a_token_without_a_launched_patient_is_not_accepted(
    client: httpx.AsyncClient, smart: FakeSmart
) -> None:
    smart.give_patient = False
    sent = query(await client.get("/smart/launch"))
    r = await client.get(f"/smart/callback?code=good-code&state={sent['state']}")
    assert r.status_code == 502


async def test_the_chart_needs_a_live_session(client: httpx.AsyncClient, smart: FakeSmart) -> None:
    assert (await client.get("/smart/session")).status_code == 401
    assert (
        await client.get("/smart/session", headers={"X-Smart-Session": "guess"})
    ).status_code == 401

    sid, _ = await sign_in(client)
    async with Session() as session:
        row = await session.get(SmartSession, sid)
        assert row is not None
        row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await session.commit()
    assert (await client.get("/smart/session", headers={"X-Smart-Session": sid})).status_code == 401


async def test_signing_out_ends_the_session(client: httpx.AsyncClient, smart: FakeSmart) -> None:
    sid, _ = await sign_in(client)
    headers = {"X-Smart-Session": sid}
    assert (await client.delete("/smart/session", headers=headers)).status_code == 204
    assert (await client.get("/smart/session", headers=headers)).status_code == 401


async def test_a_revoked_token_asks_the_user_to_launch_again(
    client: httpx.AsyncClient, smart: FakeSmart
) -> None:
    sid, _ = await sign_in(client)
    smart.reject_token = True
    r = await client.get("/smart/session", headers={"X-Smart-Session": sid})
    assert r.status_code == 401


async def test_smart_activity_is_audited_without_patient_details(
    client: httpx.AsyncClient, smart: FakeSmart, admin: dict[str, str]
) -> None:
    sid, _ = await sign_in(client)
    await client.get("/smart/session", headers={"X-Smart-Session": sid})

    entries = (await client.get("/audit", headers=admin)).json()
    actions = {(e["action"], e["resource"]) for e in entries}
    assert ("smart_login", "session") in actions
    assert ("read", "smart_chart") in actions
    assert "Rivera" not in str(entries)
