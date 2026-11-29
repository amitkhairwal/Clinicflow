# Deploying to Render

`render.yaml` in the repo root describes three things: a free Postgres database, the API as a web
service, and the React app as a static site. The static site forwards `/api/*` to the API, so the
browser only ever talks to one address and no CORS setup is needed.

This has been written against Render's docs and the pieces were run locally (the start script, the
database URL conversion, the tests on Postgres). It has not been deployed yet, so the first deploy
may need a fix.

## Steps

1. Push the repo to GitHub.
2. Make a Fernet key for the encrypted fields and keep a copy somewhere safe:

   ```bash
   python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

3. In the Render dashboard choose **New, then Blueprint**, pick this repo, and apply. Render asks for
   the two values the file leaves blank:
   - `FIELD_KEY`: the key from step 2.
   - `DEMO_PASSWORD`: the password for the three demo users. Pick something you are fine sharing
     with an interviewer, and different from the local default.
4. When the build finishes, open the API service and copy its address. Render often adds a suffix
   to the name (for example `clinicflow-api-7aw1`), because the plain name belongs to someone else.
   Put the real address in `destination` under `routes` in `render.yaml` and push. Do not skip
   this: until it is done, `/api/*` is forwarded to a stranger's server. Render redeploys the
   static site after the push.
5. Open the static site's address. Sign in as `desk@clinic.test`, `doctor@clinic.test` or
   `admin@clinic.test` with the demo password.

## Things to know

- **Free web services go to sleep** after a quiet spell. The first request afterwards can take a
  minute. Open the site once before showing it to anyone.
- **The free database expires 30 days after it is created** ([Render changelog](https://render.com/changelog/free-postgresql-instances-now-expire-after-30-days-previously-90)).
  Create a new one before then. Nothing important lives in it: the patients are on the FHIR server,
  and the demo users are recreated on every start.
- **The FHIR server is the public HAPI sandbox.** Anything entered is visible to the whole internet.
  Do not share the demo password publicly, and never enter real patient information.
- **Changing `FIELD_KEY` later** makes every stored phone number and note unreadable.
- The demo users are created when the API starts, but only if `DEMO_PASSWORD` is set.
