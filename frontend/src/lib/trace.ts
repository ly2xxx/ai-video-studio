import type { SpanView } from "../api/schema";

export interface TracedStep {
  readonly span: SpanView;
  readonly children: readonly TracedStep[];
}

/** The spans as a tree, each step with what it called. One whose parent isn't there yet stands by itself. */
export function treeOf(spans: readonly SpanView[]): readonly TracedStep[] {
  const known = new Set(spans.map(({ id }) => id));
  const children = Map.groupBy(spans, ({ parent_id }) => (parent_id !== null && known.has(parent_id) ? parent_id : null));
  const under = (parent: string | null): readonly TracedStep[] =>
    (children.get(parent) ?? []).map((span) => ({ span, children: under(span.id) }));
  return under(null);
}
