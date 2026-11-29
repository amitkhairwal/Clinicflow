import { ApiError, request, saveSession } from "./api";

function reply(status: number, body: unknown) {
  return vi
    .fn()
    .mockResolvedValue(new Response(JSON.stringify(body), { status }));
}

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
});

test("sends the saved token as a bearer header", async () => {
  saveSession({ token: "abc", role: "clinician" });
  const fetchMock = reply(200, []);
  vi.stubGlobal("fetch", fetchMock);

  await request("/patients");

  const [url, init] = fetchMock.mock.calls[0];
  expect(url).toBe("/api/patients");
  expect(new Headers(init.headers).get("Authorization")).toBe("Bearer abc");
});

test("turns a FastAPI error string into the error message", async () => {
  vi.stubGlobal("fetch", reply(403, { detail: "Your role cannot do this" }));
  await expect(request("/audit")).rejects.toMatchObject({
    status: 403,
    message: "Your role cannot do this",
  });
});

test("turns a validation error list into one readable line", async () => {
  const detail = [
    { loc: ["body", "birth_date"], msg: "birth_date cannot be in the future" },
  ];
  vi.stubGlobal("fetch", reply(422, { detail }));
  await expect(request("/patients")).rejects.toThrow(
    "birth_date: birth_date cannot be in the future",
  );
});

test("a network failure becomes an ApiError with status 0", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("failed")));
  await expect(request("/patients")).rejects.toBeInstanceOf(ApiError);
  await expect(request("/patients")).rejects.toMatchObject({ status: 0 });
});
