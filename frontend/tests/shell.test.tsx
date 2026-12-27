import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";

import { type Call, fakeStudio, makeView, open, refusal, RUN } from "./studio";

const VIEW = `GET /runs/${RUN}`;
const waiting = () => makeView("awaiting_approval");

/** Answers only whoever has the token. */
const locked = (answer: object) => (call: Call) =>
  call.headers.get("Authorization") === "Bearer secret" ? answer : refusal(401, "unauthorized");

test("a studio with a token asks for it, and goes on once it has it", async () => {
  const user = userEvent.setup();
  fakeStudio({ [VIEW]: locked(makeView("awaiting_approval")), "GET /models": locked({ scripting: [], video: [] }) });
  open(`/runs/${RUN}`);
  const dialog = await screen.findByRole("dialog", { name: "The studio needs its token" });
  await user.type(within(dialog).getByLabelText("Token"), "secret");
  await user.click(within(dialog).getByRole("button", { name: "Save" }));
  expect(await screen.findByRole("heading", { name: "The slow road" })).toBeTruthy();
});

test("a token that is refused is asked for once, not every few seconds", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const studio = fakeStudio({ [VIEW]: waiting() });
  open(`/runs/${RUN}`);
  await screen.findByRole("heading", { name: "The slow road" });
  studio.answers[VIEW] = refusal(401, "unauthorized");
  await act(() => vi.advanceTimersByTimeAsync(11_000));
  fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Cancel" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  await act(() => vi.advanceTimersByTimeAsync(30_000));
  expect(screen.queryByRole("dialog")).toBeNull();
  vi.useRealTimers();
});

test("a page that breaks says so, and that the films are safe", async () => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  fakeStudio({ [VIEW]: { run: null } });
  open(`/runs/${RUN}`);
  expect(await screen.findByRole("heading", { name: "This page has stopped working" })).toBeTruthy();
});
