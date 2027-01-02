import { useSearchParams } from "react-router-dom";

import { useSteps } from "../api/queries";
import type { RunSteps } from "../api/schema";
import { Problem } from "../parts/problem";
import { StepSheet } from "../parts/step-sheet";
import { Tracks } from "../parts/tracks";
import { useRunContext } from "./run";

/** The run as the studio keeps it: what each step changed, and where that went. */
export function BehindPage() {
  const { view } = useRunContext();
  const steps = useSteps(view.run);
  return (
    <div className="behind">
      <section aria-labelledby="behind">
        <h2 id="behind">What each step left behind</h2>
        <p>
          Pick a step. Left of the red line is all that the studio knew just then, and under each name is the place
          where it is kept.
        </p>
      </section>
      {steps.isPending && <p role="status">Reading the steps</p>}
      {steps.isError && (
        <Problem error={steps.error} what="The steps can't be shown" onRetry={() => void steps.refetch()} />
      )}
      {steps.data && <Steps run={steps.data} />}
    </div>
  );
}

function Steps({ run }: { readonly run: RunSteps }) {
  const [address, setAddress] = useSearchParams();
  const { steps } = run;
  // Without a number, or with a wrong one, it is the newest, which follows a run that goes on.
  const index = steps.findIndex(({ number }) => String(number) === address.get("step"));
  const at = index < 0 ? steps.length : index + 1;
  if (steps.length === 0) return <p className="empty">No step has begun yet.</p>;
  return (
    <>
      <Tracks run={run} at={at} onPick={(number) => setAddress({ step: String(number) }, { replace: true })} />
      <StepSheet run={run} at={at} />
      <p className="hint">
        The checkpoint holds only the run's id, for everything else is in the database. The trace's id is the run's, so
        either finds the other.
      </p>
    </>
  );
}
