# ClinicFlow

A small patient intake and appointment app. Front desk staff register patients and book
appointments, clinicians read charts and add intake notes, and an admin reviews who touched what.

The patients and appointments themselves are stored on a FHIR R4 server, not in this app's own
database. By default that is the public HAPI sandbox (`https://hapi.fhir.org/baseR4`), which
anyone on the internet can read and write. **Only ever enter made-up data.**

Backend: Python, FastAPI, SQLAlchemy 2 (async), PostgreSQL or SQLite. Frontend: React, TypeScript, Vite.

## What lives where

```
browser ──► React app ──► FastAPI ──┬──► FHIR server    Patient, Appointment
                                    └──► SQL database   users, audit log,
                                                        phone numbers (encrypted),
                                                        intake notes (encrypted)
```

Phone numbers and notes are not sent to the FHIR server. They stay in this app's own database,
encrypted with a key only this app holds. A shared FHIR sandbox is the wrong place for them.

Patients created here carry an identifier under `https://clinicflow.example/mrn`. Searches filter on
that identifier, so the list shows only patients this app created, not everyone on the sandbox.

## Roles

| | Front desk | Clinician | Admin |
|---|---|---|---|
| Register and search patients | yes | search and read | no |
| Book appointments | yes | read only | no |
| Intake notes | no | read and write | no |
| Create users, read the audit log | no | no | yes |

An admin deliberately cannot open patient records. The role that runs the system is not the role
that reads charts.

Every read or write of patient data writes an audit row: who, what action, which record id, from
which IP, and whether it worked. A request that a role is not allowed to make is logged too, as
`denied`. Audit rows hold ids only, never names or phone numbers.

## Running it

You need Python 3.11+, [uv](https://docs.astral.sh/uv/), and Node 20+.

```bash
cd backend
cp .env.example .env     # then fill in JWT_SECRET and FIELD_KEY, see the comments inside
uv sync
uv run python -m app.seed             # three demo users, one per role
uv run uvicorn app.main:app --reload  # http://localhost:8000
```

```bash
cd frontend
npm install
npm run dev                           # http://localhost:5173
```

The demo users are `desk@clinic.test`, `doctor@clinic.test` and `admin@clinic.test`. The seed script
prints their password. These are for local use only.

Interactive API docs are at `http://localhost:8000/docs` (Swagger) and `/redoc`.

The database defaults to a local SQLite file. For Postgres, set
`DATABASE_URL=postgresql+asyncpg://user:password@host/dbname`.

Tables are created on startup. There is no migration tool yet, so a schema change means recreating
the database.

## Tests

```bash
cd backend && uv run pytest          # 24 tests, FHIR server faked in memory
cd frontend && npm test              # 9 tests
```

The backend tests run on SQLite by default. To run them on Postgres, set
`TEST_DATABASE_URL=postgresql+asyncpg://...`. Both were run before this was committed, and all 24
pass on each.

What the tests check, beyond the happy path: each role is stopped where it should be, and the
refusal is logged; phone numbers and notes are not readable in the database file; the phone number
never appears in what is sent to the FHIR server; audit rows contain no patient details; ids that
could reach a different URL are rejected; a FHIR outage returns 502 instead of crashing.

## Not done, on purpose

- This is **not HIPAA compliant** and has not been through any security review. It shows the
  shape: roles, an audit trail and encrypted fields.
- No refresh tokens or password reset. Access tokens last 60 minutes.
- No rate limiting on login.
- One encryption key, no rotation.
- Searching appointments needs a patient id. The FHIR sandbox cannot list "my" appointments, since
  appointments carry no identifier of ours.

More in [docs/client-onboarding.md](docs/client-onboarding.md) and
[docs/runbook.md](docs/runbook.md).
