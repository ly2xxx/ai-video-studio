import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test, vi } from "vitest";

import { Tracks } from "../src/parts/tracks";
import { makeSteps } from "./studio";

// vitest gives an empty text for a style sheet that is imported, and the project has no types of Node.
declare const process: {
  getBuiltinModule(name: "node:fs"): { readFileSync(path: string, encoding: "utf8"): string };
};

const pickNothing = () => undefined;
const chosen = () => screen.getByRole("button", { current: "step" }).textContent;
const disabled = () => ["Back", "Next"].map((name) => screen.getByRole<HTMLButtonElement>("button", { name }).disabled);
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
