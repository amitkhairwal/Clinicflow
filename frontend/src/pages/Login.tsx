import { useState, type FormEvent } from "react";
import { api, type Session } from "../api";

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
    <form className="card login" onSubmit={submit}>
      <h1>ClinicFlow</h1>
      <p className="hint">Demo data only. Never enter real patient information.</p>
      <label>
        Email
        <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
      </label>
      <label>
        Password
        <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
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
      <hr />
      <p className="hint">Or open a chart straight from an EHR, using its own login.</p>
      <a className="button" href="/api/smart/launch">
        Open from an EHR (SMART on FHIR)
      </a>
    </form>
  );
}
