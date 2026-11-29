import { useCallback, useState } from "react";
import {
  loadSession,
  loadSmartSession,
  saveSession,
  saveSmartSession,
  type Session,
} from "./api";
import Audit from "./pages/Audit";
import { useIdleLogout } from "./useIdleLogout";
import Login from "./pages/Login";
import Logo from "./Logo";
import PatientDetail from "./pages/PatientDetail";
import SmartChart from "./pages/SmartChart";
import Patients from "./pages/Patients";

type View =
  { name: "patients" } | { name: "patient"; id: string } | { name: "audit" };

// An admin has no patient access, so their home is the audit log.
function homeFor(role: string | undefined): View {
  return role === "admin" ? { name: "audit" } : { name: "patients" };
}

// The server sends the browser back with #smart=<id>. Take the id and clear it from the address bar.
function takeSmartId(): string | null {
  const id = new URLSearchParams(window.location.hash.slice(1)).get("smart");
  if (id) {
    saveSmartSession(id);
    window.history.replaceState(null, "", window.location.pathname);
  }
  return loadSmartSession();
}

export const IDLE_MINUTES = 15;

export default function App() {
  const [smartId, setSmartId] = useState<string | null>(takeSmartId);
  const [notice, setNotice] = useState("");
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

  const signOutIdle = useCallback(() => {
    saveSession(null);
    saveSmartSession(null);
    setSession(null);
    setSmartId(null);
    setNotice(`Signed out after ${IDLE_MINUTES} minutes without activity.`);
  }, []);
  useIdleLogout(
    IDLE_MINUTES,
    session !== null || smartId !== null,
    signOutIdle,
  );

  if (smartId && !session) {
    return (
      <SmartChart
        onDone={(message) => {
          saveSmartSession(null);
          setSmartId(null);
          setNotice(message ?? "");
        }}
      />
    );
  }
  if (!session) return <Login onSignedIn={signIn} notice={notice} />;

  const isStaff = session.role !== "admin";
  return (
    <>
      <header className="bar">
        <span className="brand" style={{ color: "var(--accent)" }}>
          <Logo />
          <span style={{ color: "var(--text)" }}>ClinicFlow</span>
        </span>
        <nav>
          {isStaff && (
            <button
              aria-current={view.name !== "audit" ? "page" : undefined}
              onClick={() => setView({ name: "patients" })}
            >
              Patients
            </button>
          )}
          {session.role === "admin" && (
            <button
              aria-current={view.name === "audit" ? "page" : undefined}
              onClick={() => setView({ name: "audit" })}
            >
              Audit log
            </button>
          )}
        </nav>
        <span className="who">{session.role.replace("_", " ")}</span>
        <button onClick={signOut}>Sign out</button>
      </header>
      <main>
        {view.name === "patients" && isStaff && (
          <Patients
            role={session.role}
            onOpen={(id) => setView({ name: "patient", id })}
          />
        )}
        {view.name === "patient" && isStaff && (
          <PatientDetail
            id={view.id}
            role={session.role}
            onBack={() => setView({ name: "patients" })}
          />
        )}
        {view.name === "audit" && session.role === "admin" && <Audit />}
      </main>
    </>
  );
}
