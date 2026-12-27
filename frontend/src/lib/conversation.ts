import type { ReviewCommand } from "../api/queries";
import type { AuditEvent } from "../api/schema";
import { count } from "./words";

export interface Line {
  readonly id: string;
  readonly at: string;
  readonly who: string;
  readonly byAgent: boolean;
  readonly text: string;
}

/** What people and the studio said to each other about the script, read from the audit trail. */
export function conversation(events: readonly AuditEvent[]): readonly Line[] {
  return events.flatMap((event) => {
    const byAgent = event.actor === "agent";
    const text = byAgent ? written(event) : said(event);
    return text === null ? [] : [{ id: event.id, at: event.at, who: byAgent ? "The studio" : event.actor, byAgent, text }];
  });
}

const after = (event: AuditEvent, field: string) => event.changes.find((change) => change.field === field)?.after;

function written(event: AuditEvent): string | null {
  if (event.event !== "script_written") return null;
  return `Version ${String(after(event, "script_version"))} is written.`;
}

function said(event: AuditEvent): string | null {
  const command = (after(event, "review") as { readonly command: ReviewCommand } | undefined)?.command;
  switch (command?.action) {
    case "approve":
      return `Approved version ${command.script_version}.`;
    case "reject":
      return `Rejected version ${command.script_version}: ${command.reason}`;
    case "revise":
      return command.feedback;
    case "edit":
      return `Changed ${count(command.scenes.length, "scene")} by hand.`;
    case undefined:
      return null;
  }
}
