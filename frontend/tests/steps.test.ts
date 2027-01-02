import { describe, expect, test } from "vitest";

import { cellsAt, type Track, tracksOf, wordsOf } from "../src/lib/steps";
import { makeChange, makeStep, makeSteps, RUN } from "./fake-studio";

const titleOf = (node: string, events: string[] = [], more = {}) =>
  wordsOf(makeStep(1, node, { actor: "Mara", events, ...more }), []).title;

describe("the words of a step", () => {
  test("wordsOf gives a title, description and code location for every known node", () => {
    const nodes = [
      "ingest_sources",
      "retrieve_evidence",
      "draft_or_revise_script",
      "evaluate_policy",
      "approval_gate",
      "dispatch_scene_renders",
      "render_scene",
      "assemble_film",
      "finalize",
      "stop_without_render",
      "compensate",
    ];
    for (const node of nodes) {
      const words = wordsOf(makeStep(1, node), []);
      expect(words.title).not.toBe(node);
      expect(words.does).toMatch(/\.$/);
      expect(words.code).toBe(node);
      expect(words.file).toMatch(/^src\/studio\/.+\.py$/);
    }
  });

  test.each([
    ["review_approve", "Mara approves"],
    ["review_edit", "Mara edits"],
    ["review_revise", "Mara asks for changes"],
    ["review_reject", "Mara says no"],
  ])("wordsOf follows the review words and actor: %s", (event, title) => {
    expect(titleOf("approval_gate", [event, "something_else"])).toBe(title);
  });

  test("wordsOf handles waiting and workflow approval", () => {
    expect(titleOf("approval_gate", [], { waits: true })).toBe("A person decides");
    expect(titleOf("approval_gate")).toBe("A person decides");
    expect(titleOf("approval_gate", ["script_auto_approved"])).toBe("Nobody is asked");
  });

  test.each([
    ["run_created", "Mara asks for a film", "start"],
    ["scene_resumed", "Mara resumes a scene", "take_over"],
    ["takeover_denied", "Mara is refused a takeover", "take_over"],
    ["run_cancelled", "Mara cancels the run", "cancel"],
  ])("wordsOf follows the request of the api: %s", (event, title, code) => {
    expect(wordsOf(makeStep(1, "api", { actor: "Mara", events: [event] }), [])).toMatchObject({
      title,
      code,
      file: "src/studio/graph/service.py",
    });
  });

  test("wordsOf handles repeats", () => {
    const earlier = [
      makeStep(1, "evaluate_policy"),
      makeStep(2, "draft_or_revise_script"),
      makeStep(3, "render_scene"),
    ];
    const titles = earlier.map(({ node }) => wordsOf(makeStep(4, node), earlier).title);
    expect(titles).toEqual(["Check again", "Write it again", "Render again"]);
  });

  test("wordsOf handles failures and unknown nodes", () => {
    const failed = wordsOf(makeStep(1, "assemble_film", { events: ["assembling_started", "run_failed"] }), []);
    expect(failed.title).toBe("The run ended with: Join the film");
    expect(wordsOf(makeStep(1, "something_new"), [])).toEqual({
      title: "something_new",
      does: "The studio has no plain-language description for this step.",
      code: "something_new",
      file: "",
    });
    expect(titleOf("api", ["something_new"])).toBe("Mara asks");
  });
});

const named = (run = makeSteps(), name = "") => tracksOf(run).find((track) => track.name === name);

const job = (scene: string, status: string) => makeChange("RenderJob", scene, "render_jobs", { status });
const clip = (scene: string) => makeChange("RenderResult", scene, "render_results", { cost_usd: "0.20" });

describe("the rows", () => {
  test("tracksOf orders object rows by first change, and then adds the stores in the approved order", () => {
    expect(tracksOf(makeSteps()).map(({ name, place }) => [name, place])).toEqual([
      ["FilmRun", "Postgres, runs"],
      ["EvidenceRef", "Postgres, evidence"],
      ["FilmScript", "Postgres, scripts"],
      ["PolicyDecision", "Postgres, policy_decisions"],
      ["ScriptReview", "Postgres, review_commands"],
      ["Audit events", "Postgres, audit_events"],
      ["Spans", "Postgres and Jaeger, run_spans"],
      ["Vectors", "Postgres, pgvector, data_evidence_mock_64"],
      ["Checkpoints", "Postgres, LangGraph"],
      ["Files", "S3 bucket"],
      ["Queue", "Redis"],
    ]);
  });

  test("tracksOf labels what each object came to, which holds until the next change", () => {
    expect(named(makeSteps(), "FilmRun")?.segments).toEqual([
      { from: 1, to: 1, label: "created" },
      { from: 2, to: 3, label: "drafting" },
      { from: 4, to: 4, label: "drafting" },
      { from: 5, to: 5, label: "awaiting approval" },
      { from: 6, to: 6, label: "drafting" },
    ]);
    expect(named(makeSteps(), "FilmScript")?.segments).toEqual([
      { from: 4, to: 5, label: "version 1" },
      { from: 6, to: 6, label: "version 2" },
    ]);
    expect(named(makeSteps(), "EvidenceRef")?.segments).toEqual([{ from: 3, to: 6, label: "1 passage" }]);
    expect(named(makeSteps(), "PolicyDecision")?.segments[0]?.label).toBe("version 1 allowed, $0.60");
    expect(named(makeSteps(), "ScriptReview")?.segments[0]?.label).toBe("edit version 1");
  });

  test("tracksOf counts jobs by status, and results by number and cost", () => {
    const run = makeSteps({
      steps: [
        makeStep(1, "dispatch_scene_renders", {
          objects: [job("s01", "pending"), job("s02", "pending"), job("s03", "pending")],
          writes: ["s01", "s02", "s03"].map((id) => ({
            store: "queue",
            place: `render:${id}:1`,
            count: 1,
            what: "new",
          })),
        }),
        makeStep(2, "render_scene", {
          objects: [job("s01", "succeeded"), job("s02", "human_takeover"), clip("s01"), clip("s02")],
          writes: [
            { store: "files", place: `runs/${RUN}/clips/`, count: 2, what: "new" },
            { store: "queue", place: "render:s02:2", count: 1, what: "new" },
            { store: "queue", place: `advance:${RUN}`, count: 1, what: "new" },
          ],
        }),
        makeStep(3, "assemble_film", {
          writes: [{ store: "files", place: `runs/${RUN}/film/`, count: 2, what: "new" }],
        }),
      ],
    });
    const labels = (name: string) => named(run, name)?.segments.map(({ label }) => label);
    expect(labels("RenderJob")).toEqual(["3 pending", "1 succeeded, 1 human takeover, 1 pending"]);
    expect(labels("RenderResult")).toEqual(["2 results, $0.40"]);
    expect(labels("Files")).toEqual(["+ 2 clips", "+ film and captions"]);
    expect(labels("Queue")).toEqual(["render ×3", "render, advance"]);
  });

  test("a checkpoint says what comes next, and the last one that nothing does", () => {
    expect(named(makeSteps(), "Checkpoints")?.segments[0]).toEqual({
      from: 2,
      to: 2,
      label: "next: retrieve evidence",
    });
    const over = makeSteps({
      steps: [makeStep(1, "finalize", { bookmark: { at: "2026-03-01T09:00:00Z", next: null } })],
    });
    expect(tracksOf(over).map(({ name, segments }) => [name, segments[0]?.label])).toEqual([
      ["Checkpoints", "next: nothing"],
    ]);
  });

  test("tracksOf leaves out a row that has nothing", () => {
    const steps = makeSteps().steps.map((step) =>
      makeStep(step.number, step.node, { writes: step.writes.filter(({ store }) => store !== "queue") }),
    );
    expect(named(makeSteps({ steps }), "Queue")).toBeUndefined();
    expect(named(makeSteps({ steps }), "Files")).toBeDefined();
    expect(tracksOf(makeSteps({ steps: [] }))).toEqual([]);
  });

  test("tracksOf says what was written without a number when nobody counted", () => {
    const stores = ["database", "vectors", "files", "queue", "traces"] as const;
    const writes = stores.map((store) => ({ store, place: "somewhere", count: null, what: "new" as const }));
    const run = makeSteps({ steps: [makeStep(1, "api", { writes })] });
    const labels = tracksOf(run).flatMap(({ segments }) => segments.map(({ label }) => label));
    expect(labels).toHaveLength(stores.length);
    for (const label of labels) expect(label).toMatch(/^(?!.*null).+$/);
  });

  test("tracksOf adds up the spans and the events", () => {
    expect(named(makeSteps(), "Spans")?.segments).toEqual([
      { from: 2, to: 2, label: "+2" },
      { from: 6, to: 6, label: "+2" },
    ]);
  });
});

const track = (ends: boolean, ...segments: Track["segments"]): Track => ({ name: "x", place: "y", ends, segments });
const EIGHT = Array.from({ length: 8 }, (_, index) => makeStep(index + 1, "finalize"));
const looks = (row: Track, at: number) => cellsAt(row, at, EIGHT).map(({ span, look }) => `${look} ${span}`);

describe("the cells of a row", () => {
  test("cellsAt marks now, kept, over and ahead and fills none, and nothing known reaches beyond the chosen step", () => {
    const row = track(true, { from: 2, to: 3, label: "a" }, { from: 4, to: 8, label: "b" });
    expect(looks(row, 1)).toEqual(["none 1", "ahead 2", "ahead 5"]);
    expect(looks(row, 2)).toEqual(["none 1", "now 1", "none 1", "ahead 5"]);
    expect(looks(row, 4)).toEqual(["none 1", "over 2", "now 1", "none 4"]);
    expect(looks(row, 6)).toEqual(["none 1", "over 2", "kept 3", "none 2"]);
    expect(looks(row, 8)).toEqual(["none 1", "over 2", "kept 5"]);
  });

  test("cellsAt never calls over what adds up", () => {
    const row = track(false, { from: 1, to: 1, label: "+1" }, { from: 3, to: 3, label: "+2" });
    expect(looks(row, 3)).toEqual(["kept 1", "none 1", "now 1", "none 5"]);
  });

  test("cellsAt spans cover every step once, with an edge at the chosen one", () => {
    const run = makeSteps();
    for (const row of tracksOf(run)) {
      for (const { number: at } of run.steps) {
        let end = 0;
        const ends = cellsAt(row, at, run.steps).map(({ span }) => (end += span));
        expect(end).toBe(run.steps.length);
        expect(ends).toContain(at);
      }
    }
  });
});
