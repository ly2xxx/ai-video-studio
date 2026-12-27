import { explain } from "../lib/words";

interface Props {
  readonly error: unknown;
  /** What couldn't be done, such as "The films can't be shown". */
  readonly what?: string;
  readonly onRetry?: () => void;
}

export function Problem({ error, what, onRetry }: Props) {
  return (
    <div className="problem" role="alert">
      <p>
        {what && <strong>{what}. </strong>}
        {explain(error)}
      </p>
      {onRetry && (
        <button type="button" className="quiet" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}
