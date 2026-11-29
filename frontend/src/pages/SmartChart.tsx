import { useEffect, useState } from "react";
import { api, ApiError, type SmartChart as Chart } from "../api";

function when(iso: string | null) {
  return iso ? new Date(iso).toLocaleString() : "";
}

export default function SmartChart({
  onDone,
}: {
  onDone: (message?: string) => void;
}) {
  const [chart, setChart] = useState<Chart | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .smartChart()
      .then(setChart)
      .catch((err) => {
        // A 401 means the EHR session ran out. Send the user back to the start.
        if (err instanceof ApiError && err.status === 401) onDone(err.message);
        else
          setError(
            err instanceof Error ? err.message : "Could not load the chart",
          );
      });
  }, [onDone]);

  async function leave() {
    await api.smartSignOut().catch(() => undefined);
    onDone();
  }

  return (
    <main>
      <h2>Chart from the EHR</h2>
      <p className="hint">
        Opened through SMART on FHIR. ClinicFlow signed in with the EHR's own
        login and holds a short-lived token on its server. This view shows only
        the basics, and reads from the EHR each time.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {chart && (
        <>
          <section className="card">
            <div className="profile">
              <span className="avatar big" aria-hidden="true">
                {chart.patient.given[0]}
                {chart.patient.family[0]}
              </span>
              <h3>
                {chart.patient.given} {chart.patient.family}
              </h3>
            </div>
            <dl>
              <dt>Born</dt>
              <dd>{chart.patient.birth_date}</dd>
              <dt>Gender</dt>
              <dd>{chart.patient.gender}</dd>
              <dt>Server</dt>
              <dd>{chart.server}</dd>
              <dt>Access</dt>
              <dd>{chart.scope}</dd>
            </dl>
          </section>
          <h3>Appointments</h3>
          {chart.appointments.length === 0 ? (
            <p className="hint">None on this server.</p>
          ) : (
            <ul className="list">
              {chart.appointments.map((a) => (
                <li key={a.id}>
                  {when(a.start)} to {when(a.end)} · {a.status}
                  {a.reason ? ` · ${a.reason}` : ""}
                </li>
              ))}
            </ul>
          )}
        </>
      )}
      <button onClick={leave}>Close this chart</button>
    </main>
  );
}
