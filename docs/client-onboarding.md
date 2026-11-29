# Client onboarding guide

For a clinic or IT team connecting ClinicFlow to their own FHIR server.

## Before you start

- A FHIR **R4** server that ClinicFlow can reach over HTTPS. Check the version:
  `GET <base>/metadata` should return a CapabilityStatement with `"fhirVersion": "4.0.1"`.
- The server must allow `Patient` and `Appointment` create, read and search.
- A service account or token for the server, if it is not open. **ClinicFlow does not send
  credentials to the FHIR server yet.** Against a secured server this needs a small change in
  `app/fhir.py` first. The public sandbox needs none.
- A PostgreSQL database for ClinicFlow's own data.
- Decide who will be the first admin.

## Setup

1. Set the environment variables (a `.env` file next to the backend works):

   | Variable | Meaning |
   |---|---|
   | `FHIR_BASE` | Base URL of the FHIR server, no trailing slash |
   | `DATABASE_URL` | `postgresql+asyncpg://user:password@host/dbname` |
   | `JWT_SECRET` | Long random string. Signs login tokens |
   | `FIELD_KEY` | Fernet key. Encrypts phone numbers and notes |

   Generate the key with
   `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.

   **Back up `FIELD_KEY` somewhere safe.** If it is lost, every encrypted phone number and note
   is unreadable. If it is changed, the same happens.

2. Start the API. It creates its tables on first start.

3. Create the first admin. Run `python -m app.seed` for demo users only. For a real first admin,
   insert one row into `users` by hand with an argon2 password hash, then create the rest through
   `POST /users`.

4. Check `GET /healthz` returns `{"status": "ok"}`.

## Giving people access

An admin signs in and creates each person with `POST /users` (see `/docs`) and one of three roles:

- `front_desk`: registers patients and books appointments.
- `clinician`: reads patients and appointments, writes intake notes.
- `admin`: manages users and reads the audit log. Cannot open patient records.

Passwords need at least 10 characters. There is no password reset. An admin creates a new account.

## Checking it works

Sign in as a front desk user, register a test patient, and open that patient. Then:

1. Look the patient up on your own FHIR server. The record should be there, and it should have
   no phone number.
2. Sign in as a clinician and add a note. Confirm it is not readable in the `intake_notes` table.
3. Sign in as the admin and open the audit log. You should see each of those steps.

## Questions clinics usually ask

**Where is patient data stored?** Names, birth dates and appointments on your FHIR server. Phone
numbers, notes and audit rows in ClinicFlow's database.

**Who can see what?** See the role table in the README.

**Can we use real patient data?** Not yet. Run a security review and a compliance review first,
and read the "not done" list in the README.
