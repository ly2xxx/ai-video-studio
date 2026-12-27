import { type SyntheticEvent, useId, useState } from "react";
import { useNavigate } from "react-router-dom";

import { useModels, useStartRun } from "../api/queries";
import type { ModelChoice } from "../api/schema";
import { NOTHING } from "../lib/sources";
import { Problem } from "../parts/problem";
import { RunList } from "../parts/run-list";
import { SourcePicker } from "../parts/source-picker";

export function StartPage() {
  return (
    <div className="page start">
      <title>AI Video Studio</title>
      <NewFilm />
      <RunList />
    </div>
  );
}

function NewFilm() {
  const id = useId();
  const models = useModels();
  const start = useStartRun();
  const navigate = useNavigate();
  const [sources, setSources] = useState(NOTHING);
  const [missing, setMissing] = useState(false);

  function submit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sources.accepted.length === 0) {
      setMissing(true);
      return;
    }
    const form = new FormData(event.currentTarget);
    for (const { name, file } of sources.accepted) form.append("files", file, name);
    start.mutate(form, { onSuccess: (run) => navigate(`/runs/${run.id}`) });
  }

  return (
    <section aria-labelledby={`${id}-title`}>
      <h1 id={`${id}-title`}>New film</h1>
      <form onSubmit={submit}>
        <label htmlFor={`${id}-brief`}>What should the film tell?</label>
        <textarea id={`${id}-brief`} name="brief" rows={4} required aria-describedby={`${id}-brief-hint`} />
        <p className="hint" id={`${id}-brief-hint`}>
          One or two sentences are enough. The facts come from your files.
        </p>

        <SourcePicker
          choice={sources}
          missing={missing && sources.accepted.length === 0}
          onChange={setSources}
        />

        {models.isError ? (
          <Problem error={models.error} what="The models can't be shown" onRetry={() => void models.refetch()} />
        ) : (
          <div className="pair">
            <ModelSelect name="script_profile" label="Who writes the script" models={models.data?.scripting} />
            <ModelSelect name="video_profile" label="Who makes the clips" models={models.data?.video} />
          </div>
        )}

        <div className="choice">
          <input
            type="checkbox"
            id={`${id}-auto`}
            name="auto_approve_script"
            value="true"
            aria-describedby={`${id}-auto-hint`}
          />
          <label htmlFor={`${id}-auto`}>Skip script approval</label>
          <p className="hint" id={`${id}-auto-hint`}>
            Rendering starts, and costs money, as soon as the script is written. A film above the studio's limit for this
            is stopped before anything is rendered.
          </p>
        </div>

        {start.isError && <Problem error={start.error} what="The film wasn't started" />}
        <button type="submit" disabled={start.isPending || !models.isSuccess}>
          {start.isPending ? "Sending the files" : "Start the film"}
        </button>
      </form>
    </section>
  );
}

interface ModelSelectProps {
  readonly name: string;
  readonly label: string;
  readonly models: readonly ModelChoice[] | undefined;
}

function ModelSelect({ name, label, models }: ModelSelectProps) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id}>{label}</label>
      <select id={id} name={name} disabled={!models}>
        {models ? (
          models.map((model) => (
            <option key={model.id} value={model.id}>
              {model.label}
            </option>
          ))
        ) : (
          <option>Reading the list</option>
        )}
      </select>
    </div>
  );
}
