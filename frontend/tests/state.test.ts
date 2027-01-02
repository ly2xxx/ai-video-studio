import { describe, expect, test } from "vitest";

import { changedFields, nameOf, stateAt } from "../src/lib/state";
import { makeSteps } from "./fake-studio";

const held = (at: number) => stateAt(makeSteps().steps, at).map((object) => `${nameOf(object)} since ${object.since}`);

describe("the state after a step", () => {
  test("stateAt keeps the newest object up to the step", () => {
    expect(held(1)).toEqual(["FilmRun since 1"]);
    expect(held(3)).toEqual(["FilmRun since 2", "EvidenceRef e1 since 3"]);
    expect(held(6)).toEqual([
      "FilmRun since 6",
      "EvidenceRef e1 since 3",
      "FilmScript 1 since 4",
      "PolicyDecision 1 since 5",
      "ScriptReview 1 since 6",
      "FilmScript 2 since 6",
    ]);
  });

  test("stateAt has every field as it was just then", () => {
    const [run] = stateAt(makeSteps().steps, 5);
    expect(run?.body).toMatchObject({ status: "awaiting_approval", script_version: 1 });
    expect(run?.table).toBe("runs");
  });
});

test("nameOf names FilmRun and keyed objects", () => {
  expect(nameOf({ model: "FilmRun", key: null })).toBe("FilmRun");
  expect(nameOf({ model: "RenderJob", key: "s01" })).toBe("RenderJob s01");
});

describe("the fields that changed", () => {
  test("changedFields finds nothing when nothing changed", () => {
    expect(changedFields({ a: [1, { b: null }] }, { a: [1, { b: null }] })).toEqual([]);
  });

  test("changedFields finds nested leaves", () => {
    const before = { title: "Snails", scenes: [{ prompt: "A road." }, { prompt: "Rain." }] };
    const after = { title: "Snails", scenes: [{ prompt: "A road." }, { prompt: "A puddle." }] };
    expect(changedFields(before, after)).toEqual([{ path: "scenes[1].prompt", before: "Rain.", after: "A puddle." }]);
    expect(changedFields(before.scenes, after.scenes, "scenes")[0]?.path).toBe("scenes[1].prompt");
  });

  test("changedFields tells whole missing values", () => {
    expect(changedFields({ retry: null }, { retry: { attempt: 2 } })).toEqual([
      { path: "retry", before: null, after: { attempt: 2 } },
    ]);
    expect(changedFields({ retry: { attempt: 2 } }, { retry: null })).toEqual([
      { path: "retry", before: { attempt: 2 }, after: null },
    ]);
    expect(changedFields([1], [1, { a: 2 }], "list")).toEqual([
      { path: "list[1]", before: undefined, after: { a: 2 } },
    ]);
    expect(changedFields({ a: 1 }, {})).toEqual([{ path: "a", before: 1, after: undefined }]);
  });
});
