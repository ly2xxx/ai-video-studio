import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test } from "vitest";

import type { RunSteps } from "../src/api/schema";
import {
  expectNoAccessFault,
  fakeStudio,
  makeChange,
  makeSpan,
  makeStep,
  makeSteps,
  makeView,
  open,
  RUN,
} from "./studio";

async function look(step: number, run: RunSteps = makeSteps()) {
  fakeStudio({ [`GET /runs/${RUN}`]: makeView("awaiting_approval"), [`GET /runs/${RUN}/steps`]: run });
  open(`/runs/${RUN}/behind?step=${step}`);
  await screen.findByRole("heading", { name: "The state after this step" });
}

const card = (name: string) => {
  const found = screen.getByRole("heading", { name }).closest("article");
  if (!found) throw new Error(`${name} has no card`);
  return within(found);
};
const part = (name: string) => within(screen.getByRole("region", { name }));
const field = (name: string, of: ReturnType<typeof card>) => of.getByText(name).nextElementSibling;
const marks = (element: Element | null | undefined) =>
  [...(element?.querySelectorAll("del, ins") ?? [])].map(({ tagName, textContent }) => `${tagName} ${textContent}`);

const writes = () =>
  part("Where it went")
    .getAllByRole("row")
    .slice(1)
    .map((row) => [...row.children].map(({ textContent }) => textContent).join(" | "));

describe("the step's sheet", () => {
  test("a new object is told whole, and nothing in it is marked", async () => {
    await look(3);
    const evidence = card("EvidenceRef e1");
    expect(evidence.getByText("evidence, new")).toBeTruthy();
    expect(field("score", evidence)?.textContent).toBe("0.5");
    expect(document.querySelectorAll(".card :is(del, ins)")).toHaveLength(0);
    await expectNoAccessFault();
  });

  test("keeps the title and shows changed objects first, nested leaves marked", async () => {
    await look(6);
    const heading = screen.getByRole("heading", { level: 2, name: "6. Mara edits" });
    expect(heading.closest("section")?.getAttribute("aria-live")).toBe("polite");
    expect(screen.getAllByRole("article").map((found) => within(found).getByRole("heading").textContent)).toEqual([
      "FilmRun",
      "ScriptReview 1",
      "FilmScript 2",
    ]);
    const run = card("FilmRun");
    expect(run.getByText("runs, changed")).toBeTruthy();
    expect(marks(field("status", run))).toEqual(['DEL "awaiting_approval"', 'INS "drafting"']);
    expect(marks(field("id", run))).toEqual([]);
    const script = card("FilmScript 2");
    expect(script.getByText("scripts, new")).toBeTruthy();
    expect(marks(field("scenes", script))).toEqual(['DEL "A wide road."', 'INS "A puddle."']);
    expect(field("scenes", script)?.textContent).toContain("[1].prompt");
    await expectNoAccessFault();
  });

  test("shows unchanged objects as they were just then", async () => {
    const user = userEvent.setup();
    await look(3);
    const state = part("The state after this step");
    const run = state.getByText("FilmRun").closest("details");
    expect(run?.open).toBe(false);
    await user.click(state.getByText("FilmRun"));
    expect(run?.open).toBe(true);
    expect(run?.textContent).toContain("since step 2");
    expect(run?.textContent).toContain('"drafting"');
  });

  test("folds long fields, and opens them for whoever wants them", async () => {
    const user = userEvent.setup();
    const body = {
      short: ["a"],
      list: Array.from({ length: 3 }, () => "x".repeat(40)),
      object: { a: "y".repeat(120) },
    };
    await look(1, makeSteps({ steps: [makeStep(1, "api", { objects: [makeChange("RenderJob", "s01", "t", body)] })] }));
    const job = card("RenderJob s01");
    expect(field("short", job)?.textContent).toBe('["a"]');
    expect(job.getByText("1 field")).toBeTruthy();
    const folded = job.getByText("3 items").closest("details");
    expect(folded?.open).toBe(false);
    await user.click(job.getByText("3 items"));
    expect(folded?.open).toBe(true);
    expect(JSON.parse(folded?.querySelector("pre")?.textContent ?? "")).toEqual(body.list);
  });

  test("shows that nothing ran while Mara decided", async () => {
    await look(6);
    const lanes = part("What the trace saw").getAllByRole("listitem");
    expect(lanes.map(({ textContent }) => textContent)).toEqual([
      "approval_gatewaits_for_a_person, 2 ms",
      "Mara decidesno span, for nothing runs, 10.0 s",
      "approval_gate10 ms",
    ]);
  });

  test("shows the span tree and a failed span", async () => {
    const attributes = { "studio.scene_id": "s02", "error.type": "rate_limited" };
    const spans = [
      makeSpan("a", "video.submit", 1, 3, { status: "error", attributes }),
      makeSpan("b", "below", 1.001, 1, { parent_id: "a" }),
    ];
    await look(1, makeSteps({ steps: [makeStep(1, "render_scene", { actor: "worker", spans })] }));
    const [failed, below] = part("What the trace saw").getAllByRole("listitem");
    expect(failed?.textContent).toBe("video.submits02, rate_limited, failed, 3 ms");
    expect(below?.style.getPropertyValue("--depth")).toBe("1");
    expect(screen.getByText("This step has changed no object.")).toBeTruthy();
    expect(screen.getByText("Nothing was written.")).toBeTruthy();
  });

  test("shows writes and checkpoint next, and a missing span", async () => {
    await look(1);
    expect(screen.getByText("No span. The trace begins with the workflow's first step.")).toBeTruthy();
    expect(writes()).toEqual([
      "Postgres | runs | 1 new row",
      "Postgres | audit_events | 1 new row",
      `S3 bucket | runs/${RUN}/sources/ | new files`,
      `Redis | advance:${RUN} | 1 new name`,
    ]);
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(writes()).toEqual([
      "Postgres | runs | 1 row changed",
      "Postgres | audit_events | 2 new rows",
      "Postgres, pgvector | data_evidence_mock_64 | 7 new pieces",
      "Postgres, LangGraph | checkpoints | 3 new rows, next: retrieve_evidence",
      "Postgres and Jaeger | run_spans | 2 new rows",
    ]);
  });

  test("shows and copies the Postgres command", async () => {
    const user = userEvent.setup();
    await look(3);
    const command = `docker compose exec postgres psql -U studio -c "select body from evidence where run_id = '${RUN}'"`;
    expect(screen.getByText(command)).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Copy" }));
    expect(await screen.findByRole("button", { name: "Copied" })).toBeTruthy();
    expect(await navigator.clipboard.readText()).toBe(command);
    await user.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.getByText(/from runs where id = /)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Copy" })).toBeTruthy();
  });

  test("asks for the run itself when the step has changed nothing", async () => {
    await look(1, makeSteps({ steps: [makeStep(1, "approval_gate", { waits: true })] }));
    const command = `docker compose exec postgres psql -U studio -c "select body from runs where id = '${RUN}'"`;
    expect(screen.getByText(command)).toBeTruthy();
  });

  test("says nothing of a next step after the last checkpoint", async () => {
    const last = [{ store: "checkpoints", place: "checkpoints", count: 1, what: "new" }] as const;
    const bookmark = { at: "2026-03-01T09:00:00Z", next: null };
    await look(1, makeSteps({ steps: [makeStep(1, "finalize", { writes: last, bookmark })] }));
    expect(writes()).toEqual(["Postgres, LangGraph | checkpoints | 1 new row"]);
  });

  test("has no Copy button where the browser has no clipboard", async () => {
    Reflect.deleteProperty(navigator, "clipboard");
    await look(3);
    expect(screen.getByRole("heading", { name: "Look for yourself" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Copy" })).toBeNull();
  });

  test("the page shows the note under the sheet", async () => {
    await look(6);
    expect(screen.getByText(/^The checkpoint holds only the run's id, .* The trace's id is the run's,/)).toBeTruthy();
  });

  test("has no sheet without a step", async () => {
    fakeStudio({
      [`GET /runs/${RUN}`]: makeView("awaiting_approval"),
      [`GET /runs/${RUN}/steps`]: makeSteps({ steps: [] }),
    });
    open(`/runs/${RUN}/behind`);
    expect(await screen.findByText("No step has begun yet.")).toBeTruthy();
    expect(document.querySelector(".step-sheet")).toBeNull();
  });

  test("omits the command in a studio without Postgres", async () => {
    const run = makeSteps();
    await look(3, { ...run, stores: { ...run.stores, database: "SQLite" } });
    expect(screen.queryByText("Look for yourself")).toBeNull();
  });
});
