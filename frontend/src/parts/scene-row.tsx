import { type SyntheticEvent, useId } from "react";

import { useModels, useResumeScene } from "../api/queries";
import type { RenderErrorKind, RenderJob } from "../api/schema";
import type { PlacedScene } from "../lib/scenes";
import { minutes, SCENE_WORDS, sentence, timeOfDay } from "../lib/words";
import { Mark } from "./mark";
import { Problem } from "./problem";

interface Props {
  readonly runId: string;
  readonly placed: PlacedScene;
}

export function SceneRow({ runId, placed }: Props) {
  const { scene, number, start, seconds, job, state } = placed;
  return (
    <li id={`scene-${scene.id}`} tabIndex={-1} className="scene-row">
      <h3>
        <span className="slate" aria-hidden="true">
          {number}
        </span>
        <span className="unseen">Scene {number}:</span>{" "}
        {scene.title}
      </h3>
      <p className={state === "human_takeover" ? "status flag" : "status"}>
        <Mark state={state} />
        {SCENE_WORDS[state]}
      </p>
      <p className="hint">
        {minutes(start)} to {minutes(start + seconds)}
        {job && job.attempt > 1 && `, attempt ${job.attempt}`}
      </p>
      {job?.retry && state === "retry_scheduled" && (
        <p className="scene-note">
          {sentence(job.retry.last_error)} It is tried again at{" "}
          <time dateTime={job.retry.next_attempt_at}>{timeOfDay(job.retry.next_attempt_at)}</time> under the same key
          {job.video_model.keeps_idempotency_key && ", so it isn't billed twice"}. This is attempt {job.retry.attempt} of {job.retry.max_attempts}.
        </p>
      )}
      {job && state === "human_takeover" && <TakeOver key={job.id} runId={runId} placed={placed} job={job} />}
    </li>
  );
}

interface TakeOverProps extends Props {
  readonly job: RenderJob;
}

function TakeOver({ runId, placed: { scene, number }, job }: TakeOverProps) {
  const id = useId();
  const models = useModels();
  const resume = useResumeScene(runId);
  const used = job.video_model.profile;

  function send(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const prompt = String(form.get("prompt")).trim();
    const profile = String(form.get("video_profile") ?? used);
    resume.mutate({
      sceneId: scene.id,
      prompt: prompt === scene.prompt ? null : prompt,
      video_profile: profile === used ? null : profile,
    });
  }

  return (
    <form className="takeover" onSubmit={send}>
      {job.failure && <p>{sentence(job.failure.message)}</p>}
      <p>{whatToDo(job.failure?.kind)} The clips that are finished stay as they are.</p>
      <label htmlFor={`${id}-prompt`}>What is seen in scene {number}</label>
      <textarea id={`${id}-prompt`} name="prompt" rows={3} defaultValue={scene.prompt} required />
      {models.data && models.data.video.length > 1 && (
        <>
          <label htmlFor={`${id}-model`}>Who makes the clip</label>
          <select id={`${id}-model`} name="video_profile" defaultValue={used}>
            {models.data.video.map((model) => (
              <option key={model.id} value={model.id}>
                {model.label}
              </option>
            ))}
          </select>
        </>
      )}
      {resume.isError && <Problem error={resume.error} what="The scene wasn't changed" />}
      <button type="submit" disabled={resume.isPending}>
        Render this scene again
      </button>
    </form>
  );
}

function whatToDo(kind: RenderErrorKind | undefined) {
  if (kind === "answer_lost") {
    return "Look in the provider's account first. If the clip isn't there, render the scene again, changed or as it is.";
  }
  if (kind === undefined || kind === "content_moderation") return "Change what is seen, or the model.";
  return "The provider may have billed an earlier order, and a new one is billed again. Render the scene again as it is, or change what is seen or the model.";
}
