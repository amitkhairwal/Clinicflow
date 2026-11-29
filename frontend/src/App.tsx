import { useState } from "react";
import { loadSession, saveSession, type Session } from "./api";
import Audit from "./pages/Audit";
import Login from "./pages/Login";
import PatientDetail from "./pages/PatientDetail";
import Patients from "./pages/Patients";

type View = { name: "patients" } | { name: "patient"; id: string } | { name: "audit" };

// An admin has no patient access, so their home is the audit log.
function homeFor(role: string | undefined): View {
  return role === "admin" ? { name: "audit" } : { name: "patients" };
}

export default function App() {
  const [session, setSession] = useState<Session | null>(loadSession);
  const [view, setView] = useState<View>(() => homeFor(loadSession()?.role));

  function signIn(next: Session) {
    saveSession(next);
    setSession(next);
    setView(homeFor(next.role));
  }

  function signOut() {
    saveSession(null);
    setSession(null);
  }

  if (!session) return <Login onSignedIn={signIn} />;

  const isStaff = session.role !== "admin";
  return (
    <>
      <header className="bar">
        <strong>ClinicFlow</strong>
        <nav>
          {isStaff && <button onClick={() => setView({ name: "patients" })}>Patients</button>}
          {session.role === "admin" && <button onClick={() => setView({ name: "audit" })}>Audit log</button>}
        </nav>
        <span className="who">{session.role.replace("_", " ")}</span>
        <button onClick={signOut}>Sign out</button>
      </header>
      <main>
        {view.name === "patients" && isStaff && (
          <Patients role={session.role} onOpen={(id) => setView({ name: "patient", id })} />
        )}
        {view.name === "patient" && isStaff && (
          <PatientDetail id={view.id} role={session.role} onBack={() => setView({ name: "patients" })} />
        )}
        {view.name === "audit" && session.role === "admin" && <Audit />}
      </main>
    </>
  );
}
