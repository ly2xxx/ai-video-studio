import { useEffect, useRef } from "react";

import type { RunStep, RunSteps } from "../api/schema";
import { type Cell, cellsAt, type Track, tracksOf, wordsOf } from "../lib/steps";
import { duration } from "../lib/words";

/** Only what the colour alone would say. A cell that is still true needs no word. */
const SAID = { now: "written in this step", over: "over by now", ahead: "not there yet", kept: "", none: "" } as const;

interface TracksProps {
  readonly run: RunSteps;
  /** The number of the chosen step. */
  readonly at: number;
  readonly onPick: (number: number) => void;
}

/** The steps as clips on the table, and under them a row for everything that the run left behind. */
export function Tracks({ run, at, onPick }: TracksProps) {
  const { steps } = run;
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    // Only sideways: the page itself stays where the reader has it.
    const clip = box.current?.querySelectorAll<HTMLElement>("thead th")[at - 1];
    if (box.current && clip)
      box.current.scrollLeft = clip.offsetLeft + clip.offsetWidth - box.current.clientWidth * 0.75;
  }, [at]);
  return (
    <>
      <div className="tracks-strip" ref={box}>
        <table className="tracks">
          <caption className="unseen">The steps of this run, and what there is after step {at}</caption>
          <colgroup>
            <col />
            {steps.map(({ number }) => (
              <col key={number} />
            ))}
          </colgroup>
          <thead>
            <tr>
              <td className="track-name" aria-label="Steps">
                <div className="actions">
                  <button type="button" className="second" disabled={at <= 1} onClick={() => onPick(at - 1)}>
                    Back
                  </button>
                  <button type="button" className="second" disabled={at >= steps.length} onClick={() => onPick(at + 1)}>
                    Next
                  </button>
                </div>
              </td>
              {steps.map((step, index) => (
                <th key={step.number} scope="col" className={step.number === at ? "at" : undefined}>
                  <button
                    type="button"
                    className={`clip ${clipLook(step, at)}`}
                    aria-current={step.number === at ? "step" : undefined}
                    onClick={() => onPick(step.number)}
                  >
                    <span className="clip-number">{step.number}</span>
                    <span className="clip-title">{wordsOf(step, steps.slice(0, index)).title}</span>
                  </button>
                  <span className="tick">{took(step)}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {tracksOf(run).map((track) => (
              <Row key={track.name} track={track} at={at} steps={steps} />
            ))}
          </tbody>
        </table>
      </div>
      <ul className="legend">
        <li className="means-now">written in this step</li>
        <li>still true from before</li>
        <li className="means-over">over by now</li>
        <li className="means-ahead">not there yet</li>
        <li className="means-person">a person decides</li>
      </ul>
    </>
  );
}

/** Nothing for a request, which is saved in one go. */
function took({ began_at, ended_at }: RunStep) {
  const milliseconds = Date.parse(ended_at) - Date.parse(began_at);
  return milliseconds > 0 && duration(milliseconds);
}

const clipLook = (step: RunStep, at: number) =>
  step.number > at ? "clip-planned" : step.node === "approval_gate" ? "clip-human_takeover" : "clip-succeeded";

function Row({ track, at, steps }: { readonly track: Track; readonly at: number; readonly steps: readonly RunStep[] }) {
  return (
    <tr>
      <th scope="row" className="track-name">
        {track.name}
        <span className="hint">{track.place}</span>
      </th>
      {placed(cellsAt(track, at, steps)).map(({ cell, end }) => (
        <td key={end} colSpan={cell.span} className={end === at ? "at" : undefined}>
          {cell.look !== "none" && (
            <span className={`cell cell-${cell.look}`}>
              <span>{cell.label}</span>
              {SAID[cell.look] && <span className="unseen">, {SAID[cell.look]}</span>}
            </span>
          )}
        </td>
      ))}
    </tr>
  );
}

/** Each cell with the step that it ends with. */
function placed(cells: readonly Cell[]) {
  let end = 0;
  return cells.map((cell) => ({ cell, end: (end += cell.span) }));
}
