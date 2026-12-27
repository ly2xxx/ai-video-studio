"""What each step of the workflow does. A step may run again after a crash, so it first looks at what is saved.

The checkpoints are only a bookmark. If they are lost, the workflow starts from the first step, and each step finds its
work done."""

from collections.abc import Callable
from contextlib import suppress
from typing import Literal, TypedDict

from langgraph.types import Command, interrupt

from studio.artifacts import ArtifactStore, film_key, source_name, sources_prefix
from studio.domain import (
    ALLOWED_TRANSITIONS,
    ApprovalDecision,
    ApprovalGrant,
    ApproveScript,
    EditScript,
    FilmRun,
    FilmScript,
    JobStatus,
    ModelUsage,
    OutcomePath,
    PolicyInput,
    RejectScript,
    ReviseScript,
    RunStatus,
    clips_that_count,
    edited,
    plan_render,
    utc_now,
)
from studio.film.assembler import FilmAssembler
from studio.gateways.scripting import ScriptingGateway, ScriptRequest
from studio.graph.dispatcher import RenderDispatcher
from studio.policy import PolicyEngine
from studio.rag.index import EvidenceIndex
from studio.rag.loader import load_source
from studio.store.run_store import AlreadyRecorded, RunStore, Step

AGENT = "agent"
BEFORE_RENDERING = {RunStatus.DRAFTING, RunStatus.AWAITING_APPROVAL}


class NoEvidence(Exception):
    def __init__(self) -> None:
        super().__init__("there is nothing in the files to write about")


class RunIsOver(Exception):
    """Somebody cancelled it while a step was under way."""


class StudioState(TypedDict):
    """All that a checkpoint holds. The rest is in the store, so the two can't disagree."""

    run_id: str


class StudioNodes:
    def __init__(
        self,
        store: RunStore,
        artifacts: ArtifactStore,
        index: EvidenceIndex,
        scripting: Callable[[str], ScriptingGateway],
        policy: PolicyEngine,
        dispatcher: RenderDispatcher,
        assembler: FilmAssembler,
    ) -> None:
        self._store = store
        self._artifacts = artifacts
        self._index = index
        self._scripting = scripting
        self._policy = policy
        self._dispatcher = dispatcher
        self._assembler = assembler

    def ingest_sources(self, state: StudioState) -> None:
        if self._store.list_evidence(state["run_id"]):
            return
        self._move(state["run_id"], RunStatus.DRAFTING, _step("ingest_sources", "drafting_started"))
        keys = self._artifacts.list_keys(sources_prefix(state["run_id"]))
        documents = [load_source(source_name(key), self._artifacts.get(key)) for key in keys]
        self._index.ingest(state["run_id"], documents)
        self._store.record_event(state["run_id"], _step("ingest_sources", "sources_read"))

    def retrieve_evidence(self, state: StudioState) -> None:
        if self._store.list_evidence(state["run_id"]):
            return
        evidence = self._index.retrieve(state["run_id"], self._unfinished(state["run_id"]).brief)
        if not evidence:
            raise NoEvidence
        self._store.save_evidence(state["run_id"], evidence, _step("retrieve_evidence", "evidence_found"))

    def draft_or_revise_script(self, state: StudioState) -> None:
        run = self._unfinished(state["run_id"])
        request = self._script_request(run)
        if request is None:
            return  # this version was written, and paid for, before a crash
        reply = self._scripting(run.script_model).write(request)
        self._store.save_script(run.id, reply.script, _step("draft_or_revise_script", "script_written", reply.usage))

    def _script_request(self, run: FilmRun) -> ScriptRequest | None:
        evidence = self._store.list_evidence(run.id)
        if run.script_version is None:
            return ScriptRequest(run_id=run.id, brief=run.brief, evidence=evidence, version=1)
        review = self._store.get_review(run.id, run.script_version)
        if review is None or not isinstance(review.command, ReviseScript):
            return None
        return ScriptRequest(
            run_id=run.id,
            brief=run.brief,
            evidence=evidence,
            version=run.script_version + 1,
            previous=self._store.get_script(run.id),
            feedback=review.command.feedback,
        )

    def evaluate_policy(
        self, state: StudioState
    ) -> Command[Literal["approval_gate", "dispatch_scene_renders", "stop_without_render"]]:
        run, script = self._unfinished(state["run_id"]), self._store.get_script(state["run_id"])
        if run.status not in BEFORE_RENDERING:
            return Command(goto="dispatch_scene_renders")  # the script was approved before the bookmark was lost
        asked = PolicyInput(
            run_id=run.id,
            script=script,
            video_model=run.video_model,
            auto_approve_script=run.auto_approve_script,
        )
        decision = self._policy.evaluate(asked)
        self._store.record_policy(run.id, script.version, decision, _step("evaluate_policy", "policy_evaluated"))
        if not decision.allow:
            return Command(goto="stop_without_render")
        if not run.auto_approve_script:
            self._move(run.id, RunStatus.AWAITING_APPROVAL, _step("evaluate_policy", "approval_requested"))
        return Command(goto="approval_gate")

    def approval_gate(
        self, state: StudioState
    ) -> Command[Literal["draft_or_revise_script", "evaluate_policy", "dispatch_scene_renders", "stop_without_render"]]:
        """Waits here for a person, for days if need be. All that comes before `interrupt` runs again afterwards."""
        run = self._store.get_run(state["run_id"])
        script = self._store.get_script(run.id)
        if run.auto_approve_script:
            self._grant(run.id, script.version, ApprovalDecision.AUTO_APPROVED, AGENT)
            return Command(goto="dispatch_scene_renders")
        version: int = interrupt(script.version)
        review = self._store.get_review(run.id, version)
        if review is None:
            raise LookupError(f"nobody has decided about script {version} of run {run.id}")
        match review.command:
            case ApproveScript():
                self._grant(run.id, version, ApprovalDecision.APPROVED, review.actor)
                return Command(goto="dispatch_scene_renders")
            case RejectScript(reason=reason):
                self._grant(run.id, version, ApprovalDecision.REJECTED, review.actor, reason)
                return Command(goto="stop_without_render")
            case ReviseScript():
                step = _step("approval_gate", "revision_requested", actor=review.actor)
                self._move(run.id, RunStatus.DRAFTING, step)
                return Command(goto="draft_or_revise_script")
            case EditScript() as edit:
                self._save_edit(run.id, script, edit, review.actor)
                return Command(goto="evaluate_policy")

    def dispatch_scene_renders(self, state: StudioState) -> None:
        run, script = self._unfinished(state["run_id"]), self._store.get_script(state["run_id"])
        step = _step("dispatch_scene_renders", "renders_planned")
        jobs = [job for job in self._store.list_jobs(run.id) if job.script_version == script.version]
        if not jobs:
            now = utc_now()
            jobs = [plan_render(run.id, script.version, scene.id, run.video_model, now) for scene in script.scenes]
            self._store.add_jobs(run.id, jobs, step)
        if run.status in BEFORE_RENDERING:  # else its scenes are under way, and one may be waiting for a person
            self._move(run.id, RunStatus.RENDERING, step)
        for job in jobs:
            if job.status is JobStatus.PENDING:
                self._dispatcher.render_scene(job.id)

    def assemble_film(self, state: StudioState) -> None:
        """The graph waits before this step until every scene has its clip."""
        self._move(state["run_id"], RunStatus.ASSEMBLING, _step("assemble_film", "assembling_started"))
        run, script = self._store.get_run(state["run_id"]), self._store.get_script(state["run_id"])
        clips = clips_that_count(self._store.list_jobs(run.id), self._store.list_results(run.id))
        self._assembler.assemble(run, script, clips)

    def finalize(self, state: StudioState) -> None:
        run, script = self._store.get_run(state["run_id"]), self._store.get_script(state["run_id"])
        key, step = film_key(run.id, script.version), _step("finalize", "film_completed")
        self._move(run.id, RunStatus.COMPLETED, step, outcome=OutcomePath.SUCCESS, film_key=key)

    def stop_without_render(self, state: StudioState) -> None:
        self._move(
            state["run_id"],
            RunStatus.STOPPED_WITHOUT_RENDER,
            _step("stop_without_render", "stopped_without_render"),
            outcome=OutcomePath.STOP_WITHOUT_RENDER,
            stop_reason=self._why_it_stops(state["run_id"]),
        )

    def _unfinished(self, run_id: str) -> FilmRun:
        """Asked before a step that costs money, or that promises to."""
        run = self._store.get_run(run_id)
        if not ALLOWED_TRANSITIONS[run.status]:
            raise RunIsOver(run_id)
        return run

    def _why_it_stops(self, run_id: str) -> str | None:
        policy, approval = self._store.latest_policy(run_id), self._store.latest_approval(run_id)
        if policy is not None and not policy.allow:
            return "; ".join(violation.message for violation in policy.violations)
        return None if approval is None else approval.reason

    def _save_edit(self, run_id: str, script: FilmScript, edit: EditScript, actor: str) -> None:
        step = _step("approval_gate", "script_edited", actor=actor)
        if script.version == edit.script_version:
            self._store.save_script(run_id, edited(script, edit), step)
        self._move(run_id, RunStatus.DRAFTING, step)

    def _grant(
        self, run_id: str, version: int, decision: ApprovalDecision, actor: str, reason: str | None = None
    ) -> None:
        grant = ApprovalGrant(
            run_id=run_id, script_version=version, decision=decision, actor=actor, reason=reason, decided_at=utc_now()
        )
        with suppress(AlreadyRecorded):  # by this step, before a crash: there is one review of each version
            self._store.record_approval(grant, _step("approval_gate", f"script_{decision}", actor=actor))

    def _move(self, run_id: str, to: RunStatus, step: Step, **changes: object) -> None:
        if self._store.get_run(run_id).status is not to:
            self._store.transition(run_id, to, step, **changes)


def _step(node: str, event: str, usage: ModelUsage | None = None, actor: str = AGENT) -> Step:
    return Step(actor=actor, node=node, event=event, usage=usage)
