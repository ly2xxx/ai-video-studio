import { diffWords } from "../lib/diff";

interface Props {
  readonly before: string | undefined;
  readonly now: string;
}

/** The text, with what went and came since `before`. */
export function ChangedText({ before, now }: Props) {
  if (before === undefined || before === now) return now;
  return diffWords(before, now).map(({ kind, text }, index) => {
    const key = `${index}-${kind}`;
    if (kind === "added") return <ins key={key}>{text}</ins>;
    if (kind === "removed") return <del key={key}>{text}</del>;
    return <span key={key}>{text}</span>;
  });
}
