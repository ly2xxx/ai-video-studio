import { useSearchParams } from "react-router-dom";

import { useSteps } from "../api/queries";
import type { RunSteps } from "../api/schema";
import { wordsOf } from "../lib/steps";
import { Problem } from "../parts/problem";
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
  const step = steps[at - 1];
  if (!step) return <p className="empty">No step has begun yet.</p>;
  const words = wordsOf(step, steps.slice(0, at - 1));
  return (
    <>
      <Tracks run={run} at={at} onPick={(number) => setAddress({ step: String(number) }, { replace: true })} />
      <section className="step-sheet" aria-live="polite" aria-labelledby="step">
        <h2 id="step">
          {at}. {words.title}
        </h2>
        <p>{words.does}</p>
        <p className="hint">
          <code>{words.code}</code> in {words.file}
        </p>
      </section>
    </>
  );
}
