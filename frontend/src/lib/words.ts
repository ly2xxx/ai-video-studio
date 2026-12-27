import { ApiProblem } from "../api/client";
import type { JobStatus, RunStatus } from "../api/schema";

export const RUN_WORDS: Record<RunStatus, string> = {
  created: "Queued",
  drafting: "Being written",
  awaiting_approval: "Waits for a decision",
  rendering: "Rendering",
  human_takeover: "Needs a person",
  assembling: "Being put together",
  completed: "Ready",
  stopped_without_render: "Stopped before rendering",
  cancelled: "Cancelled",
  failed: "Failed",
};

export type SceneState = JobStatus | "planned";

export const SCENE_WORDS: Record<SceneState, string> = {
  planned: "Not started",
  pending: "Waits for its turn",
  submitted: "Being rendered",
  retry_scheduled: "Will be tried again",
  human_takeover: "Needs you",
  succeeded: "Finished",
  cancelled: "Cancelled",
};

/** An error as a sentence, with what to do about it where that isn't obvious. */
export function explain(error: unknown): string {
  if (error instanceof ApiProblem) {
    switch (error.code) {
      case "review_conflict":
        return "Somebody has already decided about this version.";
      case "stale_script":
        return "There is a newer version of the script. Read it before you decide.";
      case "run_not_found":
        return "There is no film at this address.";
      case "unauthorized":
        return "The studio needs its token. Enter it under your name at the top.";
      default:
        return sentence(error.message);
    }
  }
  return "The studio doesn't answer. Check your connection and try again.";
}

export function sentence(text: string): string {
  const words = text.replaceAll("_", " ").trim();
  const start = words.charAt(0).toUpperCase() + words.slice(1);
  return /[.!?。！？]$/.test(start) ? start : `${start}.`;
}

/** `script_approved` as "Script approved". */
export const title = (name: string) => sentence(name).slice(0, -1);

const moment = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
export const when = (at: string) => moment.format(new Date(at));

const clock = new Intl.DateTimeFormat(undefined, { timeStyle: "medium" });
export const timeOfDay = (at: string) => clock.format(new Date(at));

/** Cents, and more digits for less than a cent, so that a small cost doesn't look like none. */
export function money(usd: string): string {
  const amount = Number(usd);
  const digits = amount > 0 && amount < 0.01 ? 4 : 2;
  return `$${amount.toFixed(digits)}`;
}

export const minutes = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;

export function size(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

export function duration(milliseconds: number): string {
  if (milliseconds < 1000) return `${Math.round(milliseconds)} ms`;
  return milliseconds < 60_000 ? `${(milliseconds / 1000).toFixed(1)} s` : `${minutes(milliseconds / 1000)} min`;
}

export const count = (number: number, one: string, many = `${one}s`) => `${number} ${number === 1 ? one : many}`;
