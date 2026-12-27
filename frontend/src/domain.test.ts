import { expect, test } from "vitest";

import contract from "../../contracts/domain.schema.json";
import {
  APPROVAL_DECISIONS,
  COMPENSATION_KINDS,
  COMPENSATION_STATUSES,
  JOB_STATUSES,
  OUTCOME_PATHS,
  RENDER_ERROR_KINDS,
  REVIEW_ACTIONS,
  RUN_STATUSES,
} from "./domain";

const LISTS: Record<string, readonly string[]> = {
  ApprovalDecision: APPROVAL_DECISIONS,
  CompensationKind: COMPENSATION_KINDS,
  CompensationStatus: COMPENSATION_STATUSES,
  JobStatus: JOB_STATUSES,
  OutcomePath: OUTCOME_PATHS,
  RenderErrorKind: RENDER_ERROR_KINDS,
  RunStatus: RUN_STATUSES,
};

test("every closed list of the contract is the same here", () => {
  const inContract = Object.fromEntries(
    Object.entries(contract.$defs).flatMap(([name, schema]) => ("enum" in schema ? [[name, schema.enum]] : [])),
  );
  expect(LISTS).toEqual(inContract);
});

test("every command about a script has its action here", () => {
  const { ApproveScript, EditScript, RejectScript, ReviseScript } = contract.$defs;
  const commands = [ApproveScript, RejectScript, ReviseScript, EditScript];
  expect(REVIEW_ACTIONS).toEqual(commands.map((command) => command.properties.action.const));
});
