import type { ReactNode } from "react";

import type { SceneState } from "../lib/words";

const DRAWINGS: Record<SceneState, ReactNode> = {
  planned: <circle cx="8" cy="8" r="5.5" strokeDasharray="2.5 2.5" />,
  pending: <circle cx="8" cy="8" r="5.5" />,
  submitted: <path d="M8 2.5a5.5 5.5 0 1 1-5.5 5.5M8 5v3l2 1.5" />,
  retry_scheduled: <path d="M13 8a5 5 0 1 1-1.6-3.7M13 1.8v3h-3" />,
  human_takeover: <path d="M4 14.5V2.5l8.5 3L4 9" fill="currentColor" />,
  succeeded: <path d="m3 8.5 3.3 3.3L13 4.5" />,
  cancelled: <path d="m4 4 8 8m0-8-8 8" />,
};

/** A shape for each state. The words stand beside it, so it is hidden from a screen reader. */
export function Mark({ state }: { readonly state: SceneState }) {
  return (
    <svg className={`mark mark-${state}`} viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
      {DRAWINGS[state]}
    </svg>
  );
}
