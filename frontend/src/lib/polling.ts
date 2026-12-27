import type { FilmRun, RunStatus } from "../api/schema";

type Pace = "busy" | "waits for a person" | "over";

const PACE: Record<RunStatus, Pace> = {
  created: "busy",
  drafting: "busy",
  awaiting_approval: "waits for a person",
  rendering: "busy",
  human_takeover: "waits for a person",
  assembling: "busy",
  completed: "over",
  stopped_without_render: "over",
  cancelled: "over",
  failed: "over",
};

export const needsWatching = (status: RunStatus) => PACE[status] === "busy";
export const isOver = (status: RunStatus) => PACE[status] === "over";

/** Milliseconds until the run is read again; `false` for never. Somebody else may decide what waits for a person. */
export function pollEvery(run: Pick<FilmRun, "status" | "script_version">, decided: number | null): number | false {
  if (isTakenUp(run, decided)) return isOver(run.status) ? false : needsWatching(run.status) ? 2000 : 10_000;
  return 1000;
}

/** Whether the studio has acted on the decision about version `decided`. */
export function isTakenUp(run: Pick<FilmRun, "status" | "script_version">, decided: number | null): boolean {
  return decided === null || run.status !== "awaiting_approval" || run.script_version !== decided;
}
