import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";

import { expectNoAccessFault, fakeStudio, filmLinks, makeJob, makeView, open, refusal, RUN, stuck } from "./studio";

const VIEW = `GET /runs/${RUN}`;

describe("the film", () => {
  const RESUME = `/runs/${RUN}/scenes/s02/resume`;

  test("a scene that is stuck gets a new prompt, and only what changed is sent", async () => {
    const user = userEvent.setup();
    const studio = fakeStudio({ [VIEW]: stuck, [`POST ${RESUME}`]: new Response(null, { status: 202 }) });
    open(`/runs/${RUN}`);
    const prompt = await screen.findByLabelText("What is seen in scene 2");
    expect(screen.queryByLabelText("What is seen in scene 1")).toBeNull();
    await expectNoAccessFault();
    await user.clear(prompt);
    await user.type(prompt, "A quiet road.");
    await user.click(screen.getByRole("button", { name: "Render this scene again" }));
    await waitFor(() =>
      expect(studio.sent("POST", RESUME)[0]?.body).toEqual({ prompt: "A quiet road.", video_profile: null }),
    );
  });

  test("a scene that is stuck gets another model", async () => {
    const user = userEvent.setup();
    const studio = fakeStudio({ [VIEW]: stuck, [`POST ${RESUME}`]: new Response(null, { status: 202 }) });
    open(`/runs/${RUN}`);
    await user.selectOptions(await screen.findByLabelText("Who makes the clip"), "proxy");
    await user.click(screen.getByRole("button", { name: "Render this scene again" }));
    await waitFor(() => expect(studio.sent("POST", RESUME)[0]?.body).toEqual({ prompt: null, video_profile: "proxy" }));
  });

  test("a retry says when, why and under which key", async () => {
    const retry = { attempt: 2, max_attempts: 5, next_attempt_at: "2026-03-01T09:00:05Z", last_error: "busy", last_error_kind: "rate_limited" as const, idempotency_key: "k" };
    fakeStudio({ [VIEW]: makeView("rendering", { jobs: [makeJob("s01", "retry_scheduled", { retry })] }) });
    open(`/runs/${RUN}`);
    const note = (await screen.findByText(/isn't billed twice/)).textContent;
    expect(note).toContain("under the same key, so it isn't billed twice. This is attempt 2 of 5.");
  });

  test("a retry promises nothing for a provider that forgets the key", async () => {
    const retry = { attempt: 2, max_attempts: 5, next_attempt_at: "2026-03-01T09:00:05Z", last_error: "busy", last_error_kind: "rate_limited" as const, idempotency_key: "k" };
    const job = makeJob("s01", "retry_scheduled", { retry });
    const video_model = { ...job.video_model, keeps_idempotency_key: false };
    fakeStudio({ [VIEW]: makeView("rendering", { jobs: [{ ...job, video_model }] }) });
    open(`/runs/${RUN}`);
    const note = (await screen.findByText(/under the same key/)).textContent;
    expect(note).toContain("under the same key. This is attempt 2 of 5.");
    expect(note).not.toContain("billed");
  });

  test("a scene whose answer was lost can be rendered as it is", async () => {
    const user = userEvent.setup();
    const failure = { kind: "answer_lost" as const, message: "it may be paid already" };
    const view = makeView("human_takeover", { jobs: [makeJob("s01", "succeeded"), makeJob("s02", "human_takeover", { failure })] });
    const studio = fakeStudio({ [VIEW]: view, [`POST ${RESUME}`]: new Response(null, { status: 202 }) });
    open(`/runs/${RUN}`);
    const told = await screen.findByText(/Look in the provider's account first/);
    expect(told.textContent).toBe(
      "Look in the provider's account first. If the clip isn't there, render the scene again, changed or as it is. The clips that are finished stay as they are.",
    );
    await expectNoAccessFault();
    await user.click(screen.getByRole("button", { name: "Render this scene again" }));
    await waitFor(() => expect(studio.sent("POST", RESUME)[0]?.body).toEqual({ prompt: null, video_profile: null }));
  });

  test("is cancelled only after a second question", async () => {
    const user = userEvent.setup();
    const studio = fakeStudio({ [VIEW]: stuck, [`POST /runs/${RUN}/cancel`]: makeView("cancelled").run });
    open(`/runs/${RUN}`);
    await user.click(await screen.findByRole("button", { name: "Cancel the film" }));
    const dialog = screen.getByRole("dialog", { name: "Cancel this film?" });
    expect(dialog.textContent).toContain("1 finished clip are kept");
    expect(studio.sent("POST", `/runs/${RUN}/cancel`)).toHaveLength(0);
    await user.click(within(dialog).getByRole("button", { name: "Cancel the film" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(studio.sent("POST", `/runs/${RUN}/cancel`)).toHaveLength(1);
  });

  test("plays from the scene that is picked in the strip", async () => {
    const user = userEvent.setup();
    const view = makeView("completed", { jobs: [makeJob("s01", "succeeded"), makeJob("s02", "succeeded")] });
    fakeStudio({
      [VIEW]: { ...view, run: { ...view.run, film_key: "runs/x/film.mp4" } },
      [`GET /runs/${RUN}/film`]: filmLinks("film"),
      [`GET /runs/${RUN}/captions`]: new Response("WEBVTT\n"),
    });
    const { container } = open(`/runs/${RUN}`);
    await waitFor(() => expect(container.querySelector("video")?.src).toBe("http://store.test/film.mp4"));
    await user.click(screen.getByRole("button", { name: /^Scene 2/ }));
    expect(container.querySelector("video")?.currentTime).toBe(4);
    expect(container.querySelector(".playhead")?.closest("li")?.textContent).toContain("The road");
    expect(container.querySelector("track")?.src).toContain("WEBVTT");
  });

  test("is saved with a link of its own", async () => {
    const user = userEvent.setup();
    const view = makeView("completed", { jobs: [makeJob("s01", "succeeded"), makeJob("s02", "succeeded")] });
    const studio = fakeStudio({
      [VIEW]: { ...view, run: { ...view.run, film_key: "runs/x/film.mp4" } },
      [`GET /runs/${RUN}/film`]: filmLinks("first"),
      [`GET /runs/${RUN}/captions`]: new Response("WEBVTT\n"),
    });
    const followed: string[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function follow(this: HTMLAnchorElement) {
      followed.push(this.href);
    });
    const { container } = open(`/runs/${RUN}`);
    const save = await screen.findByRole("button", { name: "Download the film" });
    studio.answers[`GET /runs/${RUN}/film`] = filmLinks("second");
    await user.click(save);
    await waitFor(() => expect(followed).toEqual(["http://store.test/second.mp4?save_as=film.mp4"]));

    await user.click(screen.getByRole("button", { name: "Say who you are" }));
    await user.type(screen.getByLabelText("Your name"), "Mara");
    const read = studio.sent("GET", `/runs/${RUN}`).length;
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(studio.sent("GET", `/runs/${RUN}`).length).toBeGreaterThan(read));
    expect(container.querySelector("video")?.src).toBe("http://store.test/first.mp4"); // it plays on
  });

  test("leads to the scene that is stuck, again and again", async () => {
    const user = userEvent.setup();
    fakeStudio({ [VIEW]: stuck });
    const { container } = open(`/runs/${RUN}`);
    const follow = async () => {
      await user.click(await screen.findByRole("link", { name: "Go to the scene" }));
      await waitFor(() => expect(document.activeElement).toBe(container.querySelector("#scene-s02")));
    };
    await follow();
    await user.click(screen.getByRole("heading", { level: 1 }));
    await follow();
  });

  test("tells what happens while its clips are made", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const studio = fakeStudio({ [VIEW]: makeView("rendering", { jobs: [makeJob("s01", "submitted")] }) });
    open(`/runs/${RUN}`);
    await screen.findByRole("heading", { name: "What happened" });
    const read = studio.sent("GET", `/runs/${RUN}/audit`).length;
    await act(() => vi.advanceTimersByTimeAsync(5000));
    expect(studio.sent("GET", `/runs/${RUN}/audit`).length).toBeGreaterThan(read);
    vi.useRealTimers();
  });

  test("whose address has strange signs asks for that film and nothing else", async () => {
    const studio = fakeStudio({});
    open("/runs/..%2Fmodels");
    await screen.findByRole("alert");
    expect(new Set(studio.calls.map(({ path }) => path))).toEqual(new Set(["/runs/..%2Fmodels"]));
  });

  test("that isn't there leads back to the others", async () => {
    fakeStudio({ [VIEW]: refusal(404, "run_not_found") });
    open(`/runs/${RUN}`);
    expect((await screen.findByRole("alert")).textContent).toBe("There is no film at this address.");
    expect(screen.getByRole("link", { name: "Go to your films" })).toBeTruthy();
  });
});
