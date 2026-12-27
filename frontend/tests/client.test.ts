import { expect, test, vi } from "vitest";

import { ApiProblem, request, Unreachable } from "../src/api/client";
import { identity } from "../src/api/identity";
import { fakeStudio, refusal } from "./fake-studio";

test("a request says who asks, in any alphabet, and shows the token", async () => {
  const studio = fakeStudio({ "POST /x": {} });
  identity.save("玛拉", "secret");
  await request("POST", "/x", { json: { a: 1 } });
  const [call] = studio.calls;
  expect(call?.headers.get("X-Studio-Actor")).toBe("%E7%8E%9B%E6%8B%89");
  expect(call?.headers.get("Authorization")).toBe("Bearer secret");
  expect(call?.body).toEqual({ a: 1 });
});

test("without a name and a token, neither is sent", async () => {
  const studio = fakeStudio({ "GET /x": {} });
  await request("GET", "/x");
  expect([...(studio.calls[0]?.headers.keys() ?? [])]).toEqual([]);
});

test("a refusal keeps its code and its field", async () => {
  fakeStudio({ "GET /x": refusal(422, "invalid_request", "too long", "brief") });
  await expect(request("GET", "/x")).rejects.toMatchObject({ status: 422, code: "invalid_request", field: "brief" });
  expect(identity.get().tokenWanted).toBe(false);
});

test("a wrong token is asked for again", async () => {
  fakeStudio({ "GET /x": refusal(401, "unauthorized") });
  await expect(request("GET", "/x")).rejects.toBeInstanceOf(ApiProblem);
  expect(identity.get().tokenWanted).toBe(true);
});

test.each([
  ["no answer", () => Promise.reject(new TypeError("fetch failed"))],
  ["a proxy's page", () => Promise.resolve(new Response("<h1>Bad gateway</h1>", { status: 502 }))],
])("%s is not the studio's refusal", async (_, answer) => {
  vi.stubGlobal("fetch", answer);
  await expect(request("GET", "/x")).rejects.toBeInstanceOf(Unreachable);
});

test("the token is forgotten with the tab, and the name is not", () => {
  identity.save("Mara", "secret");
  expect(Object.values({ ...localStorage })).toEqual(["Mara"]);
  expect(Object.values({ ...sessionStorage })).toEqual(["secret"]);
});
