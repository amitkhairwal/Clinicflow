import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  api,
  type Appointment,
  type Note,
  type Patient,
  type Role,
} from "../api";

function when(iso: string | null) {
  return iso ? new Date(iso).toLocaleString() : "";
}

export default function PatientDetail({
  id,
  role,
  onBack,
}: {
  id: string;
  role: Role;
  onBack: () => void;
}) {
  const [patient, setPatient] = useState<Patient | null>(null);
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [notes, setNotes] = useState<Note[]>([]);
  const [error, setError] = useState("");
  const [slot, setSlot] = useState({ start: "", end: "", reason: "" });
  const [noteText, setNoteText] = useState("");

  const load = useCallback(async () => {
    try {
      setError("");
      const [p, a] = await Promise.all([
        api.getPatient(id),
        api.appointments(id),
      ]);
      setPatient(p);
      setAppointments(a);
      if (role === "clinician") setNotes(await api.notes(id));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not load this patient",
      );
    }
  }, [id, role]);

  useEffect(() => {
    load();
  }, [load]);

  async function book(e: FormEvent) {
    e.preventDefault();
    try {
      setError("");
      // datetime-local has no timezone, but the API insists on one. Use the browser's.
      await api.book({
        patient_id: id,
        start: new Date(slot.start).toISOString(),
        end: new Date(slot.end).toISOString(),
        reason: slot.reason || undefined,
      });
      setSlot({ start: "", end: "", reason: "" });
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not book");
    }
  }

  async function addNote(e: FormEvent) {
    e.preventDefault();
    try {
      setError("");
      await api.addNote(id, noteText);
      setNoteText("");
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the note");
    }
  }

  return (
    <>
      <button className="link back" onClick={onBack}>
        ← All patients
      </button>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      {patient && (
        <section className="card">
          <div className="profile">
            <span className="avatar big" aria-hidden="true">
              {patient.given[0]}
              {patient.family[0]}
            </span>
            <h2>
              {patient.given} {patient.family}
            </h2>
          </div>
          <dl>
            <dt>Born</dt>
            <dd>{patient.birth_date}</dd>
            <dt>Gender</dt>
            <dd>{patient.gender}</dd>
            {/* The API only sends a phone number to the front desk, so only show the row there. */}
            {role === "front_desk" && (
              <>
                <dt>Phone</dt>
                <dd>{patient.phone ?? "none on file"}</dd>
              </>
            )}
            <dt>MRN</dt>
            <dd className="mono">{patient.mrn}</dd>
          </dl>
        </section>
      )}

      <h3>Appointments</h3>
      {appointments.length === 0 ? (
        <p className="hint">None booked.</p>
      ) : (
        <ul className="list">
          {appointments.map((a) => (
            <li key={a.id}>
              {when(a.start)} to {when(a.end)}{" "}
              <span className={`badge ${a.status}`}>{a.status}</span>
              {a.reason ? ` · ${a.reason}` : ""}
            </li>
          ))}
        </ul>
      )}
      {role === "front_desk" && (
        <form className="card form-grid" onSubmit={book}>
          <h4 className="span2">Book an appointment</h4>
          <label>
            Starts
            <input
              type="datetime-local"
              value={slot.start}
              onChange={(e) => setSlot({ ...slot, start: e.target.value })}
              required
            />
          </label>
          <label>
            Ends
            <input
              type="datetime-local"
              value={slot.end}
              onChange={(e) => setSlot({ ...slot, end: e.target.value })}
              required
            />
          </label>
          <label>
            Reason
            <input
              value={slot.reason}
              onChange={(e) => setSlot({ ...slot, reason: e.target.value })}
            />
          </label>
          <button type="submit">Book</button>
        </form>
      )}

      {role === "clinician" && (
        <section aria-label="Intake notes">
          <h3>Intake notes</h3>
          {notes.length === 0 && <p className="hint">No notes yet.</p>}
          <ul className="list">
            {notes.map((n) => (
              <li key={n.id}>
                <span className="hint">{when(n.created_at)}</span>
                <br />
                {n.body}
              </li>
            ))}
          </ul>
          <form className="card" onSubmit={addNote}>
            <label>
              New note
              <textarea
                value={noteText}
                onChange={(e) => setNoteText(e.target.value)}
                required
                maxLength={4000}
              />
            </label>
            <button type="submit">Save note</button>
          </form>
        </section>
      )}
    </>
  );
}
