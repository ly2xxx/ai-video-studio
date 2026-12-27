import { useState } from "react";
import { Link, useMatch } from "react-router-dom";

import { useCancelRun } from "../api/queries";
import type { RunView } from "../api/schema";
import { isTakenUp } from "../lib/polling";
import { count } from "../lib/words";
import { Dialog } from "./dialog";
import { Problem } from "./problem";

interface Props {
  readonly view: RunView;
  readonly decided: number | null;
}

const LOOK = {
  created: "",
  drafting: "",
  awaiting_approval: "flag",
  rendering: "",
  human_takeover: "flag",
  assembling: "",
  completed: "done",
  stopped_without_render: "stopped",
  cancelled: "stopped",
  failed: "stopped",
} as const satisfies Record<RunView["run"]["status"], string>;

/** Where the run is, and what a person can do now. */
export function NextStep({ view, decided }: Props) {
  const { run, next_step: step } = view;
  const [asked, setAsked] = useState(false);
  const reading = useMatch("/runs/:id/script") !== null;
  const waiting = !isTakenUp(run, decided);
  const stuck = view.jobs.find((job) => job.status === "human_takeover");
  return (
    <section className={`next ${waiting ? "" : LOOK[run.status]}`} aria-label="Where it is now">
      <div role="status">
        <p className="next-headline">{waiting ? "Your decision is saved" : step.headline}</p>
        <p>{waiting ? "The studio takes it up in a moment." : step.detail}</p>
      </div>
      <div className="actions">
        {!waiting &&
          step.actions.includes("review_script") &&
          (reading ? (
            <a className="button to-decision" href="#decision">
              Decide
            </a>
          ) : (
            <Link className="button" to={`/runs/${run.id}/script`}>
              Read the script
            </Link>
          ))}
        {step.actions.includes("resume_scene") && stuck && (
          <Link className="button" to={`/runs/${run.id}#scene-${stuck.scene_id}`}>
            Go to the scene
          </Link>
        )}
        {step.actions.includes("cancel") && (
          <button type="button" className="quiet" onClick={() => setAsked(true)}>
            Cancel the film
          </button>
        )}
      </div>
      {asked && <CancelDialog view={view} onClose={() => setAsked(false)} />}
    </section>
  );
}

function CancelDialog({ view, onClose }: { readonly view: RunView; readonly onClose: () => void }) {
  const cancel = useCancelRun(view.run.id);
  const finished = view.jobs.filter((job) => job.status === "succeeded").length;
  const kept = finished > 0 ? ` The script and ${count(finished, "finished clip")} are kept.` : " The script is kept.";
  return (
    <Dialog title="Cancel this film?" onClose={onClose}>
      <p>
        No more clips are made, and this can't be taken back.
        {view.script && kept}
        {view.jobs.some((job) => job.status === "submitted") && " A clip that is being rendered now may still be billed."}
      </p>
      {cancel.isError && <Problem error={cancel.error} what="The film wasn't cancelled" />}
      <div className="actions">
        <button
          type="button"
          className="danger"
          disabled={cancel.isPending}
          onClick={() => cancel.mutate(undefined, { onSuccess: onClose })}
        >
          Cancel the film
        </button>
        <button type="button" className="quiet" onClick={onClose}>
          Go on with it
        </button>
      </div>
    </Dialog>
  );
}
