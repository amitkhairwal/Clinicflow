# Runbook

Short answers for the things that go wrong. Start with `GET /healthz`.

## The API will not start

| Message | Cause | Fix |
|---|---|---|
| `Field required` for `jwt_secret` or `field_key` | A required secret is missing | Set both in the environment or `.env` |
| `Fernet key must be 32 url-safe base64-encoded bytes` | `FIELD_KEY` is not a Fernet key | Generate one, see the onboarding guide |
| Connection refused to the database | Wrong `DATABASE_URL` or database down | Check the URL, check the database |

## Users get 502

A 502 means the API is fine but the FHIR server did not answer or refused the request.

1. Open `<FHIR_BASE>/metadata` in a browser. If that fails, the FHIR server is down or unreachable
   from where the API runs.
2. The public HAPI sandbox is shared and is sometimes slow or reset. Retry after a few minutes.
3. If only creates fail with 502 and the metadata call works, the server may be rejecting the
   resource. The 502 message carries the status code the FHIR server returned, for example `(422)`. The body is left out on purpose, since it can echo patient details.

## Users get 401

The token is missing, expired (60 minutes) or the user was removed. Signing in again fixes it. If
everyone gets 401 right after a deploy, `JWT_SECRET` changed, which invalidates all tokens.

## Users get 403

The role is not allowed to do that. This is correct behaviour. Each refusal appears in the audit
log with outcome `denied`, so an admin can see who tried what:
`GET /audit?outcome=denied`.

## Phone numbers or notes show an error or come back empty

Almost always a wrong `FIELD_KEY`. It must be the same key the data was written with. Restore the
original key from the backup. There is no way to recover the data without it.

## Patient search shows nobody

Search lists only patients carrying ClinicFlow's identifier (`https://clinicflow.example/mrn`).
Patients created straight on the FHIR server, or by another tool, will not appear. If `FHIR_BASE`
was changed, patients on the old server are no longer visible.

## Investigating who opened a record

`GET /audit` as an admin, newest first. Each row has the user id, action, resource and id, outcome
and IP. Match the user id against `users`. The log never stores patient names.

## Routine

- Back up the database and `FIELD_KEY` together. One without the other is useless.
- Rotate `JWT_SECRET` by changing it and restarting. Everyone signs in again.
- There is no log retention job. Trim `audit_log` according to your own policy.
