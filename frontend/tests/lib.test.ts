import { describe, expect, test } from "vitest";

import { ApiProblem, Unreachable } from "../src/api/client";
import type { AuditEvent, SpanView } from "../src/api/schema";
import { conversation } from "../src/lib/conversation";
import { diffCharacters, diffScenes, diffWords } from "../src/lib/diff";
import { pollEvery } from "../src/lib/polling";
import { placeScenes, sceneAt } from "../src/lib/scenes";
import { choose, sourceOf } from "../src/lib/sources";
import { treeOf } from "../src/lib/trace";
import { duration, explain, minutes, money, sentence } from "../src/lib/words";
import { makeJob, makeScript, makeView, RUN } from "./fake-studio";

const file = (name: string, size = 10) => {
  const made = new File(["x"], name);
  Object.defineProperty(made, "size", { value: size });
  return sourceOf(made);
};

const event = (id: string, actor: string, name: string, changes: AuditEvent["changes"]): AuditEvent => ({
  id,
  run_id: RUN,
  sequence: 1,
  at: "2026-03-01T09:00:00Z",
  actor,
  node: "somewhere",
  event: name,
  changes,
  trace_id: RUN,
  usage: null,
});

const span = (id: string, parent: string | null): SpanView => ({
  id,
  parent_id: parent,
  name: id,
  started_at: "2026-03-01T09:00:00Z",
  duration_ms: 1,
  status: "ok",
  attributes: {},
});

describe("what changed in a text", () => {
  test("names the words that went and came", () => {
    expect(diffWords("a slow snail", "a wet snail")).toEqual([
      { kind: "same", text: "a " },
      { kind: "removed", text: "slow" },
      { kind: "added", text: "wet" },
      { kind: "same", text: " snail" },
    ]);
  });

  test.each([
    ["", ""],
    ["", "new"],
    ["old", ""],
    ["one two three", "three two one"],
    ["蜗牛喜欢下雨", "蜗牛不喜欢下雪"],
    ["word ".repeat(2000), "word ".repeat(1999)],
  ])("loses nothing of %j and %j", (before, after) => {
    const pieces = diffWords(before, after);
    const without = (kind: string) => pieces.filter((piece) => piece.kind !== kind).map(({ text }) => text).join("");
    expect(without("added")).toBe(before);
    expect(without("removed")).toBe(after);
  });
});

describe("what the pictures depend on is compared, too:", () => {
  const mara = { id: "mara", name: "Mara", description: "An old woman." };
  const before = { ...makeScript(1), characters: [mara] };

  test("the passages of a scene, by their words and not by their id", () => {
    const evidence = before.evidence.map((passage) => ({ ...passage, quote: "Snails like shade." }));
    expect(diffScenes(before, { ...before, evidence }).map(({ kind }) => kind)).toEqual(["changed", "changed"]);
    const renamed = before.evidence.map((passage) => ({ ...passage, id: "e7" }));
    const scenes = before.scenes.map((scene) => ({ ...scene, evidence_ids: ["e7"] }));
    expect(diffScenes(before, { ...before, evidence: renamed, scenes }).map(({ kind }) => kind)).toEqual(["same", "same"]);
  });

  test("the characters", () => {
    const pip = { ...mara, id: "pip", name: "Pip" };
    const younger = { ...mara, description: "A young girl." };
    expect(diffCharacters(before, { ...before, characters: [pip, younger] })).toEqual([
      { id: "pip", before: undefined, now: pip },
      { id: "mara", before: mara, now: younger },
    ]);
    expect(diffCharacters(before, { ...before, characters: [] })).toEqual([{ id: "mara", before: mara, now: undefined }]);
  });
});

test("scenes are compared by their id, and those taken out come last", () => {
  const before = makeScript(1);
  const [first, second] = before.scenes;
  if (!first || !second) throw new Error("the script has two scenes");
  const now = { ...makeScript(2), scenes: [{ ...second, id: "s03" }, { ...first, duration_seconds: 5 }] };
  expect(diffScenes(before, now).map(({ kind, scene }) => [scene.id, kind])).toEqual([
    ["s03", "added"],
    ["s01", "changed"],
    ["s02", "removed"],
  ]);
});

test("scenes stand where they are in the film, with their job", () => {
  const placed = placeScenes(makeView("rendering", { jobs: [makeJob("s02", "submitted")] }));
  expect(placed.map(({ number, start, state }) => [number, start, state])).toEqual([
    [1, 0, "planned"],
    [2, 4, "submitted"],
  ]);
});

describe("which files can go with a film", () => {
  const MEGABYTE = 1024 * 1024;

  test.each([
    ["film.mov", 10, "only .txt"],
    ["empty.md", 0, "empty"],
    ["large.pdf", 10 * MEGABYTE + 1, "larger than 10.0 MB"],
  ])("%s of %i bytes is left out", (name, size, reason) => {
    const { accepted, refused } = choose([], [file(name, size), file("good.TXT")]);
    expect(accepted.map((source) => source.name)).toEqual(["good.TXT"]);
    expect(refused[0]?.reason).toContain(reason);
  });

  test("the limits hold for all files together", () => {
    const twenty = Array.from({ length: 20 }, (_, index) => file(`${index}.md`));
    expect(choose(twenty, [file("more.md")]).refused).toHaveLength(1);
    const large = Array.from({ length: 5 }, (_, index) => file(`${index}.pdf`, 10 * MEGABYTE));
    expect(choose([], large).accepted).toHaveLength(4);
  });

  test("a file chosen again takes the place of the first", () => {
    const { accepted } = choose([file("a.md", 1)], [file("a.md", 2)]);
    expect(accepted.map((source) => source.file.size)).toEqual([2]);
  });
});

test.each([
  ["drafting", null, 2000],
  ["awaiting_approval", null, 10_000],
  ["awaiting_approval", 1, 1000], // decided, and the studio hasn't taken it up
  ["awaiting_approval", 7, 10_000], // that decision was about another version
  ["rendering", 1, 2000],
  ["completed", 1, false],
] as const)("a run that is %s, decided %s, is read again after %s", (status, decided, pause) => {
  expect(pollEvery(makeView(status).run, decided)).toBe(pause);
});

test("the conversation has what people asked for, and each version", () => {
  const review = { command: { action: "revise", script_version: 1, feedback: "More rain." } };
  const lines = conversation([
    event("a", "agent", "script_written", [{ field: "script_version", before: null, after: 1 }]),
    event("b", "agent", "policy_evaluated", []),
    event("c", "Mara", "review_received", [{ field: "review", before: null, after: review }]),
    event("d", "worker", "render_succeeded", []),
  ]);
  expect(lines.map(({ who, text }) => `${who}: ${text}`)).toEqual(["The studio: Version 1 is written.", "Mara: More rain."]);
});

test("a step whose parent isn't there yet stands by itself", () => {
  const tree = treeOf([span("child", "node"), span("node", null), span("lost", "unknown")]);
  expect(tree.map(({ span: { id }, children }) => [id, children.length])).toEqual([
    ["node", 1],
    ["lost", 0],
  ]);
});

test("numbers and errors read as words", () => {
  expect([money("0.6"), money("0"), money("0.0021")]).toEqual(["$0.60", "$0.00", "$0.0021"]);
  expect([minutes(0), minutes(75.9)]).toEqual(["0:00", "1:15"]);
  expect([duration(0.4), duration(1500), duration(61_000)]).toEqual(["0 ms", "1.5 s", "1:01 min"]);
  expect([sentence("too_slow"), sentence("Why?"), sentence("好。")]).toEqual(["Too slow.", "Why?", "好。"]);
  expect(explain(new ApiProblem(409, "stale_script", "old"))).toContain("newer version");
  expect(explain(new ApiProblem(422, "too_many_files", "too many files"))).toBe("Too many files.");
  expect(explain(new Unreachable())).toContain("doesn't answer");
});

test("a scene is as long as the clip that its model makes", () => {
  const view = makeView("rendering");
  const video_model = { ...view.run.video_model, clip_seconds: [5, 6] };
  const swapped = makeJob("s02", "succeeded", { video_model: { ...video_model, clip_seconds: [2, 3] } });
  const scenes = placeScenes({ ...view, run: { ...view.run, video_model }, jobs: [swapped] });
  expect(scenes.map(({ start, seconds }) => [start, seconds])).toEqual([[0, 5], [5, 3]]);
  expect([0, 4.9, 5, 8].map((playhead) => sceneAt(scenes, playhead)?.number)).toEqual([1, 1, 2, 2]);
});

test("a file that can't be opened is named, and the others are taken", () => {
  const { accepted, refused } = choose([file("a.md")], [file("b.md")], ["secret.md"]);
  expect(accepted.map(({ name }) => name)).toEqual(["a.md", "b.md"]);
  expect(refused).toEqual([{ name: "secret.md", reason: "it can't be read" }]);
});
