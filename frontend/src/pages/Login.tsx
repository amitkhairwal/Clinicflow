import { useState, type FormEvent } from "react";
import { api, type Session } from "../api";
import Logo from "../Logo";

export default function Login({
  onSignedIn,
  notice,
}: {
  onSignedIn: (s: Session) => void;
  notice?: string;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await api.login(email, password);
      onSignedIn({ token: r.access_token, role: r.role });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth">
      <aside className="auth-side">
        <span className="brand">
          <Logo />
          ClinicFlow
        </span>
        <div>
          <h2>Patient intake, without the paperwork.</h2>
          <p>
            Register patients, book visits and keep notes in one place. Records
            live on a FHIR server.
          </p>
          <ul>
            <li>Role based access for front desk, clinicians and admins</li>
            <li>Every read of a chart is written to an audit log</li>
            <li>Opens charts from an EHR through SMART on FHIR</li>
          </ul>
        </div>
        <small>Demo data only. Not HIPAA compliant.</small>
      </aside>
      <div className="auth-main">
        <form className="card login" onSubmit={submit}>
          <h1>Sign in</h1>
          <p className="hint">
            Demo data only. Never enter real patient information.
          </p>
          <label>
            Email
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </label>
          <label>
            Password
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </label>
          {notice && !error && <p className="hint">{notice}</p>}
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <button type="submit" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
          <div className="sep">or open a chart from an EHR</div>
          <a className="button" href="/api/smart/launch">
            Open from an EHR (SMART on FHIR)
          </a>
        </form>
      </div>
    </div>
  );
}
