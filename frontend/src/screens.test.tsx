import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "./App";
import { saveSession, type Role } from "./api";
import Login from "./pages/Login";
import PatientDetail from "./pages/PatientDetail";

const PATIENT = {
  id: "7",
  mrn: "m1",
  given: "Asha",
  family: "Verma",
  birth_date: "1990-04-12",
  gender: "female",
  phone: null,
};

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

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Wrong email or password",
  );
  expect(onSignedIn).not.toHaveBeenCalled();
});

test("a good login hands back the token and role", async () => {
  serve({ "/auth/login": { access_token: "tok", role: "clinician" } });
  const onSignedIn = vi.fn();
  render(<Login onSignedIn={onSignedIn} />);

  await userEvent.type(screen.getByLabelText("Email"), "doctor@clinic.test");
  await userEvent.type(screen.getByLabelText("Password"), "right");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

  await waitFor(() =>
    expect(onSignedIn).toHaveBeenCalledWith({
      token: "tok",
      role: "clinician",
    }),
  );
});

function open(role: Role) {
  serve({ "/patients/7": PATIENT, "/patients/7/notes": [] });
  render(<PatientDetail id="7" role={role} onBack={() => {}} />);
}

test("front desk can book but sees no clinical notes", async () => {
  open("front_desk");
  expect(
    await screen.findByRole("heading", { name: "Asha Verma" }),
  ).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Book" })).toBeInTheDocument();
  expect(
    screen.queryByRole("region", { name: "Intake notes" }),
  ).not.toBeInTheDocument();
});

test("a clinician sees notes but cannot book", async () => {
  open("clinician");
  expect(
    await screen.findByRole("region", { name: "Intake notes" }),
  ).toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Book" }),
  ).not.toBeInTheDocument();
});

test("an admin lands on the audit log and has no patient list", async () => {
  saveSession({ token: "t", role: "admin" });
  serve();
  render(<App />);

  expect(
    await screen.findByRole("heading", { name: "Audit log" }),
  ).toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: "Patients" }),
  ).not.toBeInTheDocument();
});

test("the login page offers a SMART launch that goes through the API", () => {
  render(<Login onSignedIn={() => {}} />);
  expect(screen.getByRole("link", { name: /SMART on FHIR/ })).toHaveAttribute(
    "href",
    "/api/smart/launch",
  );
});

test("coming back from an EHR shows the chart and sends the SMART session header, not a login", async () => {
  window.location.hash = "#smart=abc123";
  const chart = {
    server: "https://ehr.example/fhir",
    scope: "launch patient/Patient.read",
    patient: {
      given: "Sam",
      family: "Rivera",
      birth_date: "1985-02-03",
      gender: "male",
    },
    appointments: [],
  };
  serve({ "/smart/session": chart });
  render(<App />);

  expect(
    await screen.findByRole("heading", { name: "Sam Rivera" }),
  ).toBeInTheDocument();
  const [, init] = (fetch as ReturnType<typeof vi.fn>).mock.calls[0];
  expect(new Headers(init.headers).get("X-Smart-Session")).toBe("abc123");
  expect(new Headers(init.headers).has("Authorization")).toBe(false);
  expect(window.location.hash).toBe(""); // the id is not left in the address bar
});

test("an expired SMART session returns to the login page with a message", async () => {
  window.location.hash = "#smart=old";
  serve(
    {
      "/smart/session": {
        detail: "SMART session missing or expired. Launch again",
      },
    },
    401,
  );
  render(<App />);

  expect(await screen.findByText(/Launch again/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument();
});

describe("signing out when idle", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  test("a signed-in user is signed out after 15 quiet minutes, and activity restarts the clock", async () => {
    saveSession({ token: "t", role: "front_desk" });
    serve();
    render(<App />);
    expect(
      screen.getByRole("heading", { name: "Patients" }),
    ).toBeInTheDocument();

    await vi.advanceTimersByTimeAsync(14 * 60_000);
    window.dispatchEvent(new Event("keydown")); // still there, so the 15 minutes start again
    await vi.advanceTimersByTimeAsync(14 * 60_000);
    expect(
      screen.getByRole("heading", { name: "Patients" }),
    ).toBeInTheDocument();

    await vi.advanceTimersByTimeAsync(2 * 60_000);
    expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByText(/15 minutes without activity/)).toBeInTheDocument();
    expect(sessionStorage.getItem("clinicflow.session")).toBeNull();
  });

  test("nobody is signed out while nobody is signed in", async () => {
    serve();
    render(<App />);
    await vi.advanceTimersByTimeAsync(20 * 60_000);
    expect(screen.queryByText(/without activity/)).not.toBeInTheDocument();
  });
});

test("a clinician's patient page has no phone row", async () => {
  open("clinician");
  await screen.findByRole("heading", { name: "Asha Verma" });
  expect(screen.queryByText("Phone")).not.toBeInTheDocument();
});

test("the front desk's patient page does", async () => {
  open("front_desk");
  await screen.findByRole("heading", { name: "Asha Verma" });
  expect(screen.getByText("Phone")).toBeInTheDocument();
});
