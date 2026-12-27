import { Link } from "react-router-dom";

import { useRuns } from "../api/queries";
import { RUN_WORDS, when } from "../lib/words";
import { Problem } from "./problem";

const FOR_A_PERSON = new Set(["awaiting_approval", "human_takeover"]);

export function RunList() {
  const runs = useRuns();
  const all = runs.data?.pages.flatMap((page) => page.runs) ?? [];
  return (
    <section aria-labelledby="films">
      <h2 id="films">Your films</h2>
      {runs.isPending && <p role="status">Looking for your films</p>}
      {runs.isError && (
        <Problem error={runs.error} what="The films can't be shown" onRetry={() => void runs.refetch()} />
      )}
      {runs.isSuccess && all.length === 0 && (
        <p className="empty">There are none yet. Say what the first one should tell, and add a file to base it on.</p>
      )}
      {all.length > 0 && (
        <ul className="runs">
          {all.map((run) => (
            <li key={run.id}>
              <Link to={run.status === "awaiting_approval" ? `/runs/${run.id}/script` : `/runs/${run.id}`}>
                {run.brief}
              </Link>
              <span className={FOR_A_PERSON.has(run.status) ? "status flag" : "status"}>{RUN_WORDS[run.status]}</span>
              <time dateTime={run.created_at}>{when(run.created_at)}</time>
            </li>
          ))}
        </ul>
      )}
      {runs.hasNextPage && (
        <button type="button" className="second" disabled={runs.isFetching} onClick={() => void runs.fetchNextPage()}>
          Show older films
        </button>
      )}
    </section>
  );
}
