import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "./App";
import { saveSession, type Role } from "./api";
import Login from "./pages/Login";
import PatientDetail from "./pages/PatientDetail";

const PATIENT = { id: "7", mrn: "m1", given: "Asha", family: "Verma", birth_date: "1990-04-12", gender: "female", phone: null };

// Answers each API path with a canned body. Anything unlisted is an empty list.
function serve(routes: Record<string, unknown> = {}, status = 200) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const path = url.replace("/api", "");
      // The longest matching prefix wins, so /patients/7/notes is not answered by /patients/7.
      const hit = Object.keys(routes)
        .filter((r) => path.startsWith(r))
        .sort((a, b) => b.length - a.length)[0];
      return new Response(JSON.stringify(hit ? routes[hit] : []), { status });
    }),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

test("a wrong password shows the server's message and does not sign in", async () => {
  serve({ "/auth/login": { detail: "Wrong email or password" } }, 401);
  const onSignedIn = vi.fn();
  render(<Login onSignedIn={onSignedIn} />);

  await userEvent.type(screen.getByLabelText("Email"), "desk@clinic.test");
  await userEvent.type(screen.getByLabelText("Password"), "wrong");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("Wrong email or password");
  expect(onSignedIn).not.toHaveBeenCalled();
});

test("a good login hands back the token and role", async () => {
  serve({ "/auth/login": { access_token: "tok", role: "clinician" } });
  const onSignedIn = vi.fn();
  render(<Login onSignedIn={onSignedIn} />);

  await userEvent.type(screen.getByLabelText("Email"), "doctor@clinic.test");
  await userEvent.type(screen.getByLabelText("Password"), "right");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

  await waitFor(() => expect(onSignedIn).toHaveBeenCalledWith({ token: "tok", role: "clinician" }));
});

function open(role: Role) {
  serve({ "/patients/7": PATIENT, "/patients/7/notes": [] });
  render(<PatientDetail id="7" role={role} onBack={() => {}} />);
}

test("front desk can book but sees no clinical notes", async () => {
  open("front_desk");
  expect(await screen.findByRole("heading", { name: "Asha Verma" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Book" })).toBeInTheDocument();
  expect(screen.queryByRole("region", { name: "Intake notes" })).not.toBeInTheDocument();
});

test("a clinician sees notes but cannot book", async () => {
  open("clinician");
  expect(await screen.findByRole("region", { name: "Intake notes" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Book" })).not.toBeInTheDocument();
});

test("an admin lands on the audit log and has no patient list", async () => {
  saveSession({ token: "t", role: "admin" });
  serve();
  render(<App />);

  expect(await screen.findByRole("heading", { name: "Audit log" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Patients" })).not.toBeInTheDocument();
});
