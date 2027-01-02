import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";

import { Tracks } from "../src/parts/tracks";
import { expectNoAccessFault, fakeStudio, makeStep, makeSteps, makeView, open, refusal, RUN } from "./studio";

// vitest gives an empty text for a style sheet that is imported, and the project has no types of Node.
declare const process: {
  getBuiltinModule(name: "node:fs"): { readFileSync(path: string, encoding: "utf8"): string };
};

const VIEW = `GET /runs/${RUN}`;
const STEPS = `GET /runs/${RUN}/steps`;
const waiting = makeView("awaiting_approval");

const pickNothing = () => undefined;
const chosen = () => screen.getByRole("button", { current: "step" }).textContent;
const disabled = () => ["Back", "Next"].map((name) => screen.getByRole<HTMLButtonElement>("button", { name }).disabled);
const clip = (name: RegExp) => screen.findByRole("button", { name });
const sheet = () => screen.getByRole("region", { name: /^\d+\. / });
const row = (name: RegExp) => within(screen.getByRole("row", { name }));
const cell = (track: RegExp, label: string) => row(track).getByText(label).parentElement?.textContent;

describe("the timeline", () => {
  test("Tracks renders clips, rows, playhead and controls", async () => {
    const user = userEvent.setup();
    const onPick = vi.fn<(number: number) => void>();
    render(<Tracks run={makeSteps()} at={3} onPick={onPick} />);
    expect(chosen()).toBe("3Find evidence");
    expect(screen.getAllByRole("columnheader").map(({ className }) => className)).toEqual(["", "", "at", "", "", ""]);
    // Every row has the edge where the red line goes on.
    expect(document.querySelectorAll("tbody .at")).toHaveLength(document.querySelectorAll("tbody tr").length);
    await user.click(screen.getByRole("button", { name: /Read the files/ }));
    await user.click(screen.getByRole("button", { name: "Next" }));
    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(onPick.mock.calls).toEqual([[2], [4], [2]]);
  });

  test("Tracks disables Back and Next at the ends", () => {
    const { rerender } = render(<Tracks run={makeSteps()} at={1} onPick={pickNothing} />);
    expect(disabled()).toEqual([true, false]);
    rerender(<Tracks run={makeSteps()} at={6} onPick={pickNothing} />);
    expect(disabled()).toEqual([false, true]);
  });

  test("Tracks shows the legend and hidden words", () => {
    render(<Tracks run={makeSteps()} at={3} onPick={pickNothing} />);
    const legend = within(screen.getByRole("list")).getAllByRole("listitem");
    expect(legend.map(({ textContent }) => textContent)).toEqual([
      "written in this step",
      "still true from before",
      "over by now",
      "not there yet",
      "a person decides",
    ]);
    expect(cell(/^EvidenceRef/, "1 passage")).toBe("1 passage, written in this step");
    expect(cell(/^FilmRun/, "created")).toBe("created, over by now");
    expect(cell(/^FilmScript/, "version 1")).toBe("version 1, not there yet");
    expect(cell(/^Vectors/, "7 pieces")).toBe("7 pieces");
    expect(document.querySelectorAll(".cell .unseen").length).toBeGreaterThan(0);
  });

  test("Tracks renders no clips or playhead for zero steps", () => {
    render(<Tracks run={makeSteps({ steps: [] })} at={0} onPick={pickNothing} />);
    expect(screen.queryAllByRole("columnheader")).toEqual([]);
    expect(screen.queryAllByRole("rowheader")).toEqual([]);
    expect(document.querySelector(".at")).toBeNull();
  });

  test("Tracks never scrolls the page", () => {
    const scrolls = [vi.spyOn(window, "scrollTo"), vi.spyOn(window, "scrollBy")];
    const { rerender } = render(<Tracks run={makeSteps()} at={1} onPick={pickNothing} />);
    rerender(<Tracks run={makeSteps()} at={6} onPick={pickNothing} />);
    for (const scroll of scrolls) expect(scroll).not.toHaveBeenCalled();
  });

  test("the styles use the named variables and keep the first column still", () => {
    const styles = process.getBuiltinModule("node:fs").readFileSync("src/styles.css", "utf8");
    for (const name of ["ink", "tape", "petrol", "line", "pencil", "stop"]) expect(styles).toContain(`  --${name}: #`);
    expect(styles).toMatch(/\.tracks-strip \{[^}]*overflow-x: auto;/);
    expect(styles).toMatch(/\.track-name \{[^}]*position: sticky;/);
    const [, own = ""] = styles.split("/* Behind the scenes");
    expect(own).toMatch(/@media \(width < 45rem\) \{\s*\.tracks-strip/);
    expect(own).not.toMatch(/#[\da-f]{3,8}\b|box-shadow|font-family/);
  });
});

describe("the page", () => {
  test("the behind tab is selected and the scene strip is hidden", async () => {
    const user = userEvent.setup();
    fakeStudio({ [VIEW]: waiting, [STEPS]: makeSteps() });
    const { router } = open(`/runs/${RUN}`);
    expect(await screen.findByRole("button", { name: /The kerb/ })).toBeTruthy();
    await user.click(screen.getByRole("link", { name: "Behind the scenes" }));
    await clip(/Mara edits/);
    expect(router.state.location.pathname).toBe(`/runs/${RUN}/behind`);
    expect(screen.getByRole("link", { name: "Behind the scenes" }).getAttribute("aria-current")).toBe("page");
    expect(screen.queryByRole("button", { name: /The kerb/ })).toBeNull();
  });

  test("picking a step replaces the address and updates the sheet", async () => {
    const user = userEvent.setup();
    fakeStudio({ [VIEW]: waiting, [STEPS]: makeSteps() });
    const { router } = open(`/runs/${RUN}/behind`);
    await user.click(await clip(/Read the files/));
    await user.click(await clip(/Find evidence/));
    expect(router.state.location.search).toBe("?step=3");
    expect(router.state.historyAction).toBe("REPLACE");
    expect(chosen()).toBe("3Find evidence");
    expect(sheet().textContent).toMatch(
      /^3\. Find evidenceThe brief is the question\..*retrieve_evidence in src.studio.graph.nodes\.py/,
    );
  });

  test("Back and Next stop at the ends", async () => {
    const user = userEvent.setup();
    fakeStudio({ [VIEW]: waiting, [STEPS]: makeSteps() });
    open(`/runs/${RUN}/behind?step=2`);
    await user.click(await screen.findByRole("button", { name: "Back" }));
    expect(chosen()).toBe("1Mara asks for a film");
    expect(disabled()).toEqual([true, false]);
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(chosen()).toBe("2Read the files");
    await user.click(await clip(/Mara edits/));
    expect(disabled()).toEqual([false, true]);
  });

  test("the chosen step sheet is live", async () => {
    fakeStudio({ [VIEW]: waiting, [STEPS]: makeSteps() });
    open(`/runs/${RUN}/behind?step=6`);
    await clip(/Mara edits/);
    expect(sheet().getAttribute("aria-live")).toBe("polite");
    expect(sheet().textContent).toMatch(/^6\. Mara edits.*approval_gate in src.studio.graph.nodes\.py/);
  });

  test("the behind page shows no access fault", async () => {
    fakeStudio({ [VIEW]: waiting, [STEPS]: makeSteps() });
    open(`/runs/${RUN}/behind?step=3`);
    expect(await clip(/Mara edits/)).toBeTruthy();
    await expectNoAccessFault();
  });

  test.each(["", "?step=99", "?step=0", "?step=two", "?step="])(
    "a missing or wrong step selects the newest step: %j",
    async (search) => {
      fakeStudio({ [VIEW]: waiting, [STEPS]: makeSteps() });
      open(`/runs/${RUN}/behind${search}`);
      await clip(/Mara edits/);
      expect(chosen()).toBe("6Mara edits");
    },
  );

  test("an error shows Problem with retry", async () => {
    const user = userEvent.setup();
    const studio = fakeStudio({ [VIEW]: waiting, [STEPS]: refusal(500, "steps_failed") });
    open(`/runs/${RUN}/behind`);
    expect(await screen.findByText(/The steps can't be shown/)).toBeTruthy();
    studio.answers[STEPS] = makeSteps();
    await user.click(screen.getByRole("button", { name: /again/i }));
    expect(await clip(/Mara edits/)).toBeTruthy();
  });

  test("a continuing run follows the newest step, unless somebody has picked one", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const steps = makeSteps();
    const studio = fakeStudio({ [VIEW]: makeView("rendering"), [STEPS]: steps });
    const { router } = open(`/runs/${RUN}/behind`);
    await clip(/Mara edits/);
    const grow = async (node: string) => {
      const known = (studio.answers[STEPS] as typeof steps).steps;
      studio.answers[STEPS] = makeSteps({ steps: [...known, makeStep(known.length + 1, node)] });
      await act(() => vi.advanceTimersByTimeAsync(2100));
    };
    await grow("evaluate_policy");
    await waitFor(() => expect(chosen()).toBe("7Check again"));
    await act(() => router.navigate("?step=2"));
    await grow("dispatch_scene_renders");
    expect(await clip(/Order the clips/)).toBeTruthy();
    expect(chosen()).toBe("2Read the files");
    vi.useRealTimers();
  });

  test("a run with zero steps says so", async () => {
    fakeStudio({ [VIEW]: waiting, [STEPS]: makeSteps({ steps: [] }) });
    open(`/runs/${RUN}/behind`);
    expect(await screen.findByText("No step has begun yet.")).toBeTruthy();
  });
});
