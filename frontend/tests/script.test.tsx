import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test } from "vitest";

import type { FilmScript } from "../src/api/schema";
import { expectNoAccessFault, fakeStudio, makeScript, makeView, open, refusal, RUN, stuck } from "./studio";

const VIEW = `GET /runs/${RUN}`;
const REVIEW = `/runs/${RUN}/review`;
const waiting = (script?: FilmScript) => makeView("awaiting_approval", script && { script });

describe("the script", () => {
  test("is approved once, for the version that was read", async () => {
    const user = userEvent.setup();
    const studio = fakeStudio({ [VIEW]: waiting(), [`POST ${REVIEW}`]: new Response(null, { status: 202 }) });
    open(`/runs/${RUN}/script`);
    await user.click(await screen.findByRole("button", { name: "Approve and render" }));
    expect(await screen.findByText("Your decision is saved")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Approve and render" })).toBeNull();
    expect(studio.sent("POST", REVIEW).map(({ body }) => body)).toEqual([{ action: "approve", script_version: 1 }]);
  });

  test("shows what changed since the version before, with its sources", async () => {
    const [first, second] = makeScript().scenes;
    if (!first || !second) throw new Error("the script has two scenes");
    const now = { ...makeScript(2), scenes: [{ ...first, narration: "Rain is great news." }, second] };
    fakeStudio({ [VIEW]: waiting(now), [`GET /runs/${RUN}/scripts/1`]: makeScript(1) });
    const { container } = open(`/runs/${RUN}/script`);
    await waitFor(() => expect(container.querySelector("ins")?.textContent).toBe("great"));
    expect(container.querySelector("del")?.textContent).toBe("good");
    expect(screen.getAllByText("Changed")).toHaveLength(1);
    expect(screen.getAllByText("From snails.md")).toHaveLength(2);
    await expectNoAccessFault();
  });

  test("is changed by hand: only the changed scene is sent, and not before it is saved", async () => {
    const user = userEvent.setup();
    const studio = fakeStudio({ [VIEW]: waiting(), [`POST ${REVIEW}`]: new Response(null, { status: 202 }) });
    open(`/runs/${RUN}/script`);
    await user.click(await screen.findByRole("button", { name: "Edit scene 2" }));
    const heard = screen.getByLabelText("Heard");
    await user.clear(heard);
    await user.type(heard, "It is wide.");
    await user.click(screen.getByRole("button", { name: "Keep this change" }));
    expect(screen.getByText("Changed, not saved")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Approve and render" })).toBeNull();
    expect(studio.sent("POST", REVIEW)).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "Save 1 changed scene as version 2" }));
    const changed = { ...makeScript().scenes[1], narration: "It is wide." };
    await waitFor(() =>
      expect(studio.sent("POST", REVIEW)[0]?.body).toEqual({ action: "edit", script_version: 1, scenes: [changed] }),
    );
  });

  test("isn't left by accident with changes in it", async () => {
    const user = userEvent.setup();
    fakeStudio({ [VIEW]: waiting() });
    const { router } = open(`/runs/${RUN}/script`);
    await user.click(await screen.findByRole("button", { name: "Edit scene 1" }));
    await user.type(screen.getByLabelText("Title"), "!");
    await user.click(screen.getByRole("button", { name: "Keep this change" }));
    await user.click(screen.getByRole("link", { name: "Film" }));
    await user.click(await screen.findByRole("button", { name: "Stay here" }));
    expect(router.state.location.pathname).toBe(`/runs/${RUN}/script`);
    await user.click(screen.getByRole("link", { name: "Film" }));
    await user.click(await screen.findByRole("button", { name: "Leave and drop the changes" }));
    await waitFor(() => expect(router.state.location.pathname).toBe(`/runs/${RUN}`));
  });

  test("keeps what somebody is writing when another version arrives", async () => {
    const user = userEvent.setup();
    const studio = fakeStudio({ [VIEW]: waiting(), [`GET /runs/${RUN}/scripts/1`]: makeScript(1) });
    const { client } = open(`/runs/${RUN}/script`);
    await user.click(await screen.findByRole("button", { name: "Edit scene 2" }));
    await user.type(screen.getByLabelText("Heard"), " And wet.");
    studio.answers[VIEW] = waiting(makeScript(2));
    await client.invalidateQueries();

    expect((await screen.findByRole("alert")).textContent).toContain("Somebody else has decided about version 1");
    expect(screen.getByLabelText<HTMLTextAreaElement>("Heard").value).toBe("It is far. And wet.");
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Keep this change" }).disabled).toBe(true);
    await user.click(screen.getByRole("button", { name: "Drop my changes" }));
    expect(await screen.findByRole("option", { name: "2, the newest" })).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("isn't decided while words in a scene's form aren't kept", async () => {
    const user = userEvent.setup();
    fakeStudio({ [VIEW]: waiting() });
    open(`/runs/${RUN}/script`);
    await user.click(await screen.findByRole("button", { name: "Edit scene 1" }));
    expect(screen.getByRole("button", { name: "Approve and render" })).toBeTruthy();
    await user.type(screen.getByLabelText("Title"), "!");
    expect(screen.queryByRole("button", { name: "Approve and render" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Drop it" }));
    expect(screen.getByRole("button", { name: "Approve and render" })).toBeTruthy();
  });

  test("isn't decided while an older version is read", async () => {
    const user = userEvent.setup();
    const older = { ...makeScript(1), title: "Before", logline: "A snail stays at home." };
    fakeStudio({ [VIEW]: waiting(makeScript(2)), [`GET /runs/${RUN}/scripts/1`]: older });
    open(`/runs/${RUN}/script`);
    await user.click(await screen.findByRole("button", { name: "Edit scene 1" }));
    await user.type(screen.getByLabelText("Heard"), " New words.");
    const versions = screen.getByLabelText<HTMLSelectElement>("Version");
    expect(versions.disabled).toBe(true); // another version would take the form away
    await user.click(screen.getByRole("button", { name: "Keep this change" }));

    await user.selectOptions(versions, "1");
    expect(await screen.findByText("A snail stays at home.")).toBeTruthy();
    expect(screen.queryByText(/New words/)).toBeNull();
    expect(screen.queryByRole("button", { name: /^(Approve|Save|Edit)/ })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Read version 2" }));
    expect(screen.getByText("Changed, not saved")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Save 1 changed scene as version 3" })).toBeTruthy();
  });

  test("keeps the wish for another version while a scene is changed", async () => {
    const user = userEvent.setup();
    fakeStudio({ [VIEW]: waiting() });
    open(`/runs/${RUN}/script`);
    await user.type(await screen.findByLabelText("What should be different?"), "More rain");
    await user.click(screen.getByRole("button", { name: "Edit scene 1" }));
    await user.type(screen.getByLabelText("Title"), "!");
    expect(screen.getByLabelText<HTMLTextAreaElement>("What should be different?").value).toBe("More rain");
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Ask for a new version" }).disabled).toBe(true);
    await user.click(screen.getByRole("link", { name: "Film" }));
    expect(await screen.findByRole("dialog", { name: "Leave without saving?" })).toBeTruthy();
  });

  test("takes a wish that wasn't sent along to the version that a change by hand makes", async () => {
    const user = userEvent.setup();
    const studio = fakeStudio({
      [VIEW]: waiting(),
      [`POST ${REVIEW}`]: new Response(null, { status: 202 }),
      [`GET /runs/${RUN}/scripts/1`]: makeScript(1),
    });
    const { client } = open(`/runs/${RUN}/script`);
    await user.type(await screen.findByLabelText("What should be different?"), "More rain");
    expect(screen.getByRole<HTMLButtonElement>("button", { name: "Approve and render" }).disabled).toBe(true);
    await user.click(screen.getByRole("button", { name: "Edit scene 1" }));
    await user.type(screen.getByLabelText("Title"), "!");
    await user.click(screen.getByRole("button", { name: "Keep this change" }));
    await user.click(screen.getByRole("button", { name: "Save 1 changed scene as version 2" }));
    await screen.findByText("Your decision is saved");
    expect(screen.queryByRole("alert")).toBeNull();
    studio.answers[VIEW] = waiting(makeScript(2));
    await act(() => client.invalidateQueries());
    await screen.findByRole("option", { name: "2, the newest" });
    await user.click(screen.getByRole("button", { name: "Ask for a new version" }));
    const wish = { action: "revise", feedback: "More rain", script_version: 2 };
    await waitFor(() => expect(studio.sent("POST", REVIEW).at(-1)?.body).toEqual(wish));
  });

  test("doesn't say that a rejection failed when it was the approval", async () => {
    const user = userEvent.setup();
    fakeStudio({ [VIEW]: waiting(), [`POST ${REVIEW}`]: new Response("busy", { status: 502 }) });
    open(`/runs/${RUN}/script`);
    await user.click(await screen.findByRole("button", { name: "Approve and render" }));
    await screen.findByRole("alert");
    await user.click(screen.getByRole("button", { name: "Reject the script" }));
    expect(within(screen.getByRole("dialog")).queryByRole("alert")).toBeNull();
  });

  test("keeps the reason when the studio can't take it", async () => {
    const user = userEvent.setup();
    const studio = fakeStudio({ [VIEW]: waiting(), [`POST ${REVIEW}`]: new Response("busy", { status: 502 }) });
    open(`/runs/${RUN}/script`);
    await user.click(await screen.findByRole("button", { name: "Reject the script" }));
    const dialog = screen.getByRole("dialog", { name: "Reject this script?" });
    await user.type(within(dialog).getByLabelText("Why?"), "Too slow");
    await user.click(within(dialog).getByRole("button", { name: "Reject the script" }));
    expect((await within(dialog).findByRole("alert")).textContent).toContain("The script wasn't rejected");
    studio.answers[`POST ${REVIEW}`] = new Response(null, { status: 202 });
    await user.click(within(dialog).getByRole("button", { name: "Reject the script" }));
    expect(await screen.findByText("Your decision is saved")).toBeTruthy();
    expect(studio.sent("POST", REVIEW).at(-1)?.body).toEqual({ action: "reject", reason: "Too slow", script_version: 1 });
  });

  test("shows that a character looks different now", async () => {
    const mara = { id: "mara", name: "Mara", description: "An old woman." };
    const now = { ...makeScript(2), characters: [{ ...mara, description: "A young woman." }] };
    fakeStudio({ [VIEW]: waiting(now), [`GET /runs/${RUN}/scripts/1`]: { ...makeScript(1), characters: [mara] } });
    const { container } = open(`/runs/${RUN}/script`);
    const text = (kind: string) => Array.from(container.querySelectorAll(`.characters ${kind}`), (part) => part.textContent);
    await waitFor(() => expect(text("del")).toEqual(["An", "old"]));
    expect(text("ins")).toEqual(["A", "young"]);
  });

  test("is rejected with a reason", async () => {
    const user = userEvent.setup();
    const studio = fakeStudio({ [VIEW]: waiting(), [`POST ${REVIEW}`]: new Response(null, { status: 202 }) });
    open(`/runs/${RUN}/script`);
    await user.click(await screen.findByRole("button", { name: "Reject the script" }));
    const dialog = screen.getByRole("dialog", { name: "Reject this script?" });
    await user.type(within(dialog).getByLabelText("Why?"), "Not true.");
    await user.click(within(dialog).getByRole("button", { name: "Reject the script" }));
    await waitFor(() =>
      expect(studio.sent("POST", REVIEW)[0]?.body).toEqual({ action: "reject", script_version: 1, reason: "Not true." }),
    );
  });

  test("says so when somebody else was quicker", async () => {
    const user = userEvent.setup();
    fakeStudio({ [VIEW]: waiting(), [`POST ${REVIEW}`]: refusal(409, "review_conflict") });
    open(`/runs/${RUN}/script`);
    await user.click(await screen.findByRole("button", { name: "Approve and render" }));
    expect((await screen.findByRole("alert")).textContent).toContain("Somebody has already decided");
  });

  test("names the rules it breaks", async () => {
    const violations = [{ rule: "max_scenes", message: "13 scenes, and 12 are allowed" }];
    const policy = { allow: false, violations, policy_version: "1", estimated_render_cost_usd: "9.10" };
    fakeStudio({ [VIEW]: makeView("awaiting_approval", { policy }) });
    open(`/runs/${RUN}/script`);
    expect(await screen.findByText("13 scenes, and 12 are allowed.")).toBeTruthy();
    expect(screen.getByText("$9.10")).toBeTruthy();
  });

  test("leads to a scene that is stuck", async () => {
    const user = userEvent.setup();
    fakeStudio({ [VIEW]: stuck });
    const { container } = open(`/runs/${RUN}/script`);
    await user.click(await screen.findByRole("link", { name: "Go to the scene" }));
    await waitFor(() => expect(document.activeElement).toBe(container.querySelector("#scene-s02")));
  });
});
