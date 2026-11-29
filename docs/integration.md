# Connecting hospital systems

ClinicFlow takes patients in two ways besides the front desk: an HL7 v2 feed from a hospital
system, and a SMART on FHIR launch from an EHR. This page is for the person wiring one up.

## HL7 v2 ADT feed

Most hospital systems still announce "patient admitted" or "patient details changed" as HL7 v2
messages. ClinicFlow accepts three of them and writes the result to the FHIR server.

```
POST /hl7/adt
Authorization: Bearer <token of a user with the interface role>
Content-Type: x-application/hl7-v2+er7

MSH|^~\&|EPIC|MERCY|CLINICFLOW|CLINIC|20261201101500||ADT^A01|MSG0001|P|2.5
EVN|A01|20261201101500
PID|1||MRN123^^^MERCY^MR||Rivera^Sam||19850203|M|||12 Oak St||5550100
PV1|1|I|WARD1^101^A|||||||||||||||V0001|||||||||||||||||||||||||20261201100000
```

Segments end with a carriage return. A newline works too.

| Message | Meaning | What ClinicFlow does |
|---|---|---|
| ADT^A01 | Admit | Create or update the Patient, open an Encounter |
| ADT^A04 | Register | Create or update the Patient |
| ADT^A08 | Update | Create or update the Patient |

Anything else (A03 discharge, ORU results and so on) is rejected with an AR.

### Field mapping

| HL7 v2 field | FHIR R4 | Notes |
|---|---|---|
| PID-3.1 patient id | `Patient.identifier` (system `.../mrn`) | The key for create-or-update |
| PID-5.1 / PID-5.2 | `Patient.name.family` / `.given` | |
| PID-7 date of birth | `Patient.birthDate` | `YYYYMMDD`. Must not be in the future |
| PID-8 sex | `Patient.gender` | M male, F female, O or A other, U or N unknown |
| PID-13 phone | not sent to FHIR | Kept in ClinicFlow's database, encrypted |
| PV1-2 patient class | `Encounter.class` | I `IMP`, O `AMB`, E `EMER` |
| PV1-19 visit number | `Encounter.identifier` (system `.../visit`) | A repeat admit with the same number adds nothing |
| PV1-44, else EVN-2, else MSH-7 | `Encounter.period.start` | No offset in the time is read as UTC |
| MSH-10 control id | none | Used to spot a message sent twice |

`Encounter.status` is always `in-progress`. Discharge is not handled, so a visit is never closed.
Fields not listed above are ignored.

### The reply

The body of the response is an HL7 ACK. The first field of the MSA segment tells the sender what
to do.

| HTTP | MSA | Meaning | Sender should |
|---|---|---|---|
| 200 | AA | Applied, or already applied earlier | Carry on |
| 422 | AR | The message is wrong (the text says which field) | Fix it. Resending as is will fail again |
| 502 | AE | The FHIR server could not be reached | Resend later. Nothing was recorded |
| 401, 403 | none | Missing token, or the user is not an interface user | Fix the account |

Resending is safe. A message whose control id (MSH-10) was already applied returns AA with
"Duplicate", and changes nothing. A failed attempt is not remembered, so the resend does the work.
Two admits that differ only in message id but share a visit number make one Encounter.

An AR text names the field and never repeats what was in it, so a rejected message does not
spread patient details into the sender's logs.

### Limits

- Messages over 64 KB are rejected.
- Messages are applied in the order they arrive. An old A08 arriving after a newer one will
  overwrite it. There is no check on message time.
- No MLLP (the TCP framing hospitals often use). Put a small bridge in front, or use an
  integration engine that can post over HTTP.
- The interface account is for machines. It cannot read charts.

## SMART on FHIR launch

An EHR user can open a patient's chart in ClinicFlow without a second login. This is the standard
OAuth2 authorization code flow with PKCE.

1. The user clicks "Open from an EHR", which goes to `/smart/launch`.
2. ClinicFlow checks the server is on its allowlist, reads its
   `.well-known/smart-configuration`, and sends the browser to the server's login with a one-time
   `state` and a PKCE challenge.
3. The EHR signs the user in, lets them pick a patient, and sends the browser back to
   `/smart/callback` with a code.
4. ClinicFlow swaps the code for a token, using the PKCE verifier. The token stays on the server,
   encrypted. The browser only gets a random session id.
5. The chart page reads the patient and their appointments from the EHR with that token.

Settings:

| Variable | Meaning |
|---|---|
| `SMART_ISSUERS` | Comma-separated FHIR base URLs ClinicFlow may launch against. Anything else is refused |
| `SMART_CLIENT_ID` | The client id registered with the EHR |
| `SMART_REDIRECT_URI` | Must match the one registered, and point at `/smart/callback` on the API |
| `APP_URL` | Where the browser lands afterwards |
| `SMART_STANDALONE_LAUNCH` | Launch-options string for servers that need one. Leave `e30` for the public sandbox |

Not done: the `id_token` is not verified, and the EHR session lasts at most 15 minutes.

## Privacy safeguards

- Request addresses in the access log are cut at the `?`, and the HTTP client's own logging is
  off, so a search for a surname does not reach the log. `tests/test_privacy.py` pushes made-up
  names through every route and fails if one shows up in a log line.
- Only the front desk is sent a phone number. Clinicians and admins get `null`.
- Someone who stops using the screen for 15 minutes is signed out. The server token also expires
  after 30 minutes.

## Onboarding checklist

Technical:

- [ ] FHIR server is R4 and reachable over HTTPS from ClinicFlow
- [ ] Database is Postgres, with backups
- [ ] `JWT_SECRET` and `FIELD_KEY` are set, and `FIELD_KEY` is backed up separately
- [ ] The interface user exists, and its password lives in the sending system's secret store
- [ ] A test ADT^A04 returns AA, and the patient shows on the FHIR server
- [ ] The same message sent twice returns "Duplicate"
- [ ] A test message with a bad sex code returns AR
- [ ] For SMART: the redirect URI is registered with the EHR and `SMART_ISSUERS` lists it

Questions for the client, before real data goes anywhere:

1. Is the FHIR server one your organization runs, and is it covered by a business associate
   agreement with whoever hosts it?
2. Who hosts ClinicFlow, and do they sign a business associate agreement?
3. What message types and versions does your HL7 system send? Do you need discharge (A03)?
4. Which people need the interface, front desk, clinician or admin role? Who approves access?
5. How long must audit logs be kept, and who reviews them?
6. What is your rule for a lost laptop or a leaving employee?
7. Is there any patient information that must not leave your network at all?

ClinicFlow has not been through a security review and is not HIPAA compliant. These questions are
for finding out what a real deployment would need.
