import type { RenderJob, RunView, SceneSpec, VideoModelConfig } from "../api/schema";
import type { SceneState } from "./words";

export interface PlacedScene {
  readonly scene: SceneSpec;
  readonly number: number;
  /** Seconds from the start of the film. */
  readonly start: number;
  /** How long its clip is. */
  readonly seconds: number;
  readonly job: RenderJob | undefined;
  readonly state: SceneState;
}

/** The studio's own rule: the shortest clip the model makes that is long enough, or else its longest. */
function clipSeconds({ clip_seconds: lengths }: VideoModelConfig, wanted: number): number {
  if (lengths.length === 0) return wanted;
  const enough = lengths.filter((seconds) => seconds >= wanted);
  return enough.length > 0 ? Math.min(...enough) : Math.max(...lengths);
}

/** The scenes in their order, each with its place in the film and the job that counts. */
export function placeScenes({ run, script, jobs }: Pick<RunView, "run" | "script" | "jobs">): readonly PlacedScene[] {
  const byScene = new Map(jobs.map((job) => [job.scene_id, job]));
  let start = 0;
  return (script?.scenes ?? []).map((scene, index) => {
    const job = byScene.get(scene.id);
    const seconds = clipSeconds(job?.video_model ?? run.video_model, scene.duration_seconds);
    const placed = { scene, number: index + 1, start, seconds, job, state: job?.status ?? "planned" } as const;
    start += seconds;
    return placed;
  });
}

export const lengthOf = (scenes: readonly PlacedScene[]) =>
  scenes.reduce((sum, { seconds }) => sum + seconds, 0);

/** The scene that is seen `playhead` seconds into the film. At its very end, that is the last one. */
export const sceneAt = (scenes: readonly PlacedScene[], playhead: number) =>
  scenes.findLast(({ start }) => start <= playhead);
