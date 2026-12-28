import { vi } from "vitest";

import type { AuditTrail, FilmScript, ModelChoices, RenderJob, RunPage, RunStatus, RunView } from "../src/api/schema";

export const RUN = "8db0b559d8e94da4adc006eae79f3349";
const AT = "2026-03-01T09:00:00Z";
const MODEL = {
  profile: "mock",
  provider: "mock",
  model: "mock-video",
  resolution: "1280x720",
  cost_per_second_usd: "0.05",
  clip_seconds: [],
  keeps_idempotency_key: true,
} as const;

export const MODELS: ModelChoices = {
  scripting: [{ id: "mock", label: "Offline demo" }],
  video: [
    { id: "mock", label: "Offline demo" },
    { id: "proxy", label: "LiteLLM proxy" },
  ],
};

export function makeScript(version = 1): FilmScript {
  const scene = { character_ids: [], evidence_ids: ["e1"], duration_seconds: 4 };
  return {
    version,
    title: "The slow road",
    logline: "A snail crosses a road.",
    characters: [],
    scenes: [
      { ...scene, id: "s01", title: "The kerb", prompt: "A kerb in the rain.", narration: "Rain is good news." },
      { ...scene, id: "s02", title: "The road", prompt: "A wide road.", narration: "It is far." },
    ],
    evidence: [{ id: "e1", source_name: "snails.md", chunk_id: "c1", quote: "Snails like rain.", score: 0.5 }],
  };
}

export function makeJob(scene: string, status: RenderJob["status"], more: Partial<RenderJob> = {}): RenderJob {
  return {
    id: `job-${scene}`,
    run_id: RUN,
    script_version: 1,
    scene_id: scene,
    video_model: MODEL,
    idempotency_key: "k",
    status,
    attempt: 1,
    provider_job_id: null,
    retry: null,
    failure: null,
    provider_called: true,
    order_open: false,
    revision: 1,
    created_at: AT,
    updated_at: AT,
    ...more,
  };
}

export function makeView(status: RunStatus, more: Partial<Omit<RunView, "run">> = {}): RunView {
  const script = more.script === undefined ? makeScript() : more.script;
  return {
    run: {
      id: RUN,
      brief: "Why do snails like rain?",
      status,
      outcome: null,
      stop_reason: null,
      auto_approve_script: false,
      script_model: "mock",
      video_model: MODEL,
      script_version: script?.version ?? null,
      film_key: null,
      created_at: AT,
      updated_at: AT,
    },
    policy: { allow: true, violations: [], policy_version: "1", estimated_render_cost_usd: "0.40" },
    approval: null,
    jobs: [],
    next_step: { path: null, headline: "Where it is", detail: "What it means.", provider_called: false, actions: [] },
    ...more,
    script,
  };
}

export interface Call {
  readonly method: string;
  readonly path: string;
  readonly headers: Headers;
  readonly body: unknown;
}

type Answer = Response | object;

/** A studio that answers from a list, and remembers what it was asked. An answer can be changed later. */
export function fakeStudio(answers: Record<string, Answer | ((call: Call) => Answer)>) {
  const all: typeof answers = {
    "GET /models": MODELS,
    "GET /runs": { runs: [] } satisfies RunPage,
    [`GET /runs/${RUN}/audit`]: { events: [] } satisfies AuditTrail,
    ...answers,
  };
  const calls: Call[] = [];
  vi.stubGlobal("fetch", async (address: string, init: RequestInit) => {
    const { pathname } = new URL(address, "http://studio.test");
    const body: unknown = typeof init.body === "string" ? JSON.parse(init.body) : init.body;
    const call = { method: init.method ?? "GET", path: pathname.replace("/api", ""), headers: new Headers(init.headers), body };
    calls.push(call);
    const known = all[`${call.method} ${call.path}`];
    const answer = typeof known === "function" ? known(call) : known;
    if (answer === undefined) return refusal(404, "not_found", `the test has no ${call.method} ${call.path}`);
    return answer instanceof Response ? answer.clone() : Response.json(answer);
  });
  return {
    calls,
    answers: all,
    sent: (method: string, path: string) => calls.filter((call) => call.method === method && call.path === path),
  };
}

export const filmLinks = (name: string) => ({
  video_url: `http://store.test/${name}.mp4`,
  download_url: `http://store.test/${name}.mp4?save_as=film.mp4`,
  expires_at: "2099-01-01T00:00:00Z",
});

export const refusal = (status: number, code: string, message = "no", field: string | null = null) =>
  Response.json({ code, message, field }, { status });

const FAILURE = { kind: "content_moderation", message: "the prompt was blocked" } as const;

/** The second scene waits for a person. */
export const stuck = makeView("human_takeover", {
  jobs: [makeJob("s01", "succeeded"), makeJob("s02", "human_takeover", { failure: FAILURE })],
  next_step: { path: "human_takeover", headline: "A scene needs you", detail: "Look.", provider_called: true, actions: ["resume_scene", "cancel"] },
});
