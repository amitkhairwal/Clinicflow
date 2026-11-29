import { useEffect, useState, type FormEvent } from "react";
import { api, type Patient, type Role } from "../api";

const EMPTY = {
  given: "",
  family: "",
  birth_date: "",
  gender: "female",
  phone: "",
};

export default function Patients({
  role,
  onOpen,
}: {
  role: Role;
  onOpen: (id: string) => void;
}) {
  const [family, setFamily] = useState("");
  const [patients, setPatients] = useState<Patient[] | null>(null);
  const [error, setError] = useState("");
  const [form, setForm] = useState(EMPTY);
  const [saving, setSaving] = useState(false);

  async function load(name: string) {
    try {
      setError("");
      setPatients(await api.searchPatients(name));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load patients");
    }
  }

  useEffect(() => {
    load("");
  }, []);

  async function register(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    try {
      setError("");
      const made = await api.createPatient({
        ...form,
        phone: form.phone || null,
      } as Omit<Patient, "id" | "mrn">);
      setForm(EMPTY);
      onOpen(made.id);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not register the patient",
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <h2>Patients</h2>
      <p className="sub">
        Search by family name, or register someone new below.
      </p>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault();
          load(family);
        }}
      >
        <input
          aria-label="Family name"
          placeholder="Search by family name"
          value={family}
          onChange={(e) => setFamily(e.target.value)}
        />
        <button type="submit">Search</button>
      </form>

      {patients === null ? (
        <p>Loading…</p>
      ) : patients.length === 0 ? (
        <p className="hint">No patients yet.</p>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Born</th>
              <th>MRN</th>
            </tr>
          </thead>
          <tbody>
            {patients.map((p) => (
              <tr key={p.id}>
                <td>
                  <div className="who-cell">
                    <span className="avatar" aria-hidden="true">
                      {p.given[0]}
                      {p.family[0]}
                    </span>
                    <button className="link" onClick={() => onOpen(p.id)}>
                      {p.given} {p.family}
                    </button>
                  </div>
                </td>
                <td>{p.birth_date}</td>
                <td className="mono">{p.mrn}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {role === "front_desk" && (
        <form className="card form-grid" onSubmit={register}>
          <h3 className="span2">Register a patient</h3>
          <label>
            Given name
            <input
              value={form.given}
              onChange={(e) => setForm({ ...form, given: e.target.value })}
              required
            />
          </label>
          <label>
            Family name
            <input
              value={form.family}
              onChange={(e) => setForm({ ...form, family: e.target.value })}
              required
            />
          </label>
          <label>
            Date of birth
            <input
              type="date"
              value={form.birth_date}
              onChange={(e) => setForm({ ...form, birth_date: e.target.value })}
              required
            />
          </label>
          <label>
            Gender
            <select
              value={form.gender}
              onChange={(e) => setForm({ ...form, gender: e.target.value })}
            >
              <option value="female">Female</option>
              <option value="male">Male</option>
              <option value="other">Other</option>
              <option value="unknown">Unknown</option>
            </select>
          </label>
          <label className="span2">
            Phone (kept here, encrypted, not sent to the FHIR server)
            <input
              value={form.phone}
              onChange={(e) => setForm({ ...form, phone: e.target.value })}
            />
          </label>
          <button type="submit" disabled={saving}>
            {saving ? "Saving…" : "Register"}
          </button>
        </form>
      )}
    </>
  );
}
