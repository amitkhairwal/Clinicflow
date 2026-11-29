export type Role = "admin" | "clinician" | "front_desk";

export interface Patient {
  id: string;
  mrn: string | null;
  given: string;
  family: string;
  birth_date: string | null;
  gender: string | null;
  phone: string | null;
}

export interface Appointment {
  id: string;
  patient_id: string | null;
  start: string | null;
  end: string | null;
  status: string;
  reason: string | null;
}

export interface Note {
  id: number;
  author_id: number;
  body: string;
  created_at: string;
}

export interface AuditEntry {
  id: number;
  at: string;
  user_id: number | null;
  action: string;
  resource: string;
  resource_id: string | null;
  outcome: string;
  ip: string | null;
}

export interface Session {
  token: string;
  role: Role;
}

export interface SmartChart {
  server: string;
  scope: string;
  patient: {
    given: string;
    family: string;
    birth_date: string | null;
    gender: string | null;
  };
  appointments: Appointment[];
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

// sessionStorage, not localStorage: closing the tab signs the user out.
const KEY = "clinicflow.session";

export function loadSession(): Session | null {
  try {
    return JSON.parse(sessionStorage.getItem(KEY) ?? "null");
  } catch {
    return null;
  }
}

export function saveSession(session: Session | null): void {
  if (session) sessionStorage.setItem(KEY, JSON.stringify(session));
  else sessionStorage.removeItem(KEY);
}

// The SMART session id is not a ClinicFlow login. It only opens the one chart the EHR launched.
const SMART_KEY = "clinicflow.smart";

export function loadSmartSession(): string | null {
  try {
    return sessionStorage.getItem(SMART_KEY);
  } catch {
    return null;
  }
}

export function saveSmartSession(id: string | null): void {
  if (id) sessionStorage.setItem(SMART_KEY, id);
  else sessionStorage.removeItem(SMART_KEY);
}

// FastAPI sends {detail: "text"} for most errors and {detail: [...]} for validation errors.
function messageFrom(body: unknown, fallback: string): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map(
        (d: { loc?: string[]; msg?: string }) =>
          `${d.loc?.slice(1).join(".")}: ${d.msg}`,
      )
      .join("; ");
  }
  return fallback;
}

export async function request<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const token = loadSession()?.token;
  const smart = loadSmartSession();
  const headers = new Headers(init.headers);
  if (smart && path.startsWith("/smart/"))
    headers.set("X-Smart-Session", smart);
  if (init.body) headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let response: Response;
  try {
    response = await fetch(`/api${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "Cannot reach the server");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok)
    throw new ApiError(response.status, messageFrom(body, response.statusText));
  return body as T;
}

const post = (body: unknown): RequestInit => ({
  method: "POST",
  body: JSON.stringify(body),
});

export const api = {
  login: (email: string, password: string) =>
    request<{ access_token: string; role: Role }>(
      "/auth/login",
      post({ email, password }),
    ),
  searchPatients: (family: string) =>
    request<Patient[]>(
      `/patients${family ? `?family=${encodeURIComponent(family)}` : ""}`,
    ),
  getPatient: (id: string) => request<Patient>(`/patients/${id}`),
  createPatient: (data: Omit<Patient, "id" | "mrn">) =>
    request<Patient>("/patients", post(data)),
  appointments: (patientId: string) =>
    request<Appointment[]>(`/appointments?patient_id=${patientId}`),
  book: (data: {
    patient_id: string;
    start: string;
    end: string;
    reason?: string;
  }) => request<Appointment>("/appointments", post(data)),
  notes: (patientId: string) => request<Note[]>(`/patients/${patientId}/notes`),
  addNote: (patientId: string, body: string) =>
    request<Note>(`/patients/${patientId}/notes`, post({ body })),
  smartChart: () => request<SmartChart>("/smart/session"),
  smartSignOut: () => request<null>("/smart/session", { method: "DELETE" }),
  audit: (outcome?: string) =>
    request<AuditEntry[]>(`/audit${outcome ? `?outcome=${outcome}` : ""}`),
};
