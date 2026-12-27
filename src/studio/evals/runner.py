"""Takes each case through the real studio: its own database, retrieval, policy and workflow, and no renderer."""

from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
from pydantic import TypeAdapter

from studio.container import open_container
from studio.domain import DomainModel, Text
from studio.evals.checks import CHECKS, EvalCase, Observed
from studio.graph.service import NewRun, SourceFile
from studio.policy import load_rules
from studio.settings import Settings
from studio.store.run_store import RecordNotFound
from studio.worker.inline import Hands, InlineDispatcher

CASES = Path(__file__).with_name("cases.yaml")


class Verdict(DomainModel):
    case: Text
    check: Text
    problem: Text | None

    @property
    def passed(self) -> bool:
        return self.problem is None


def load_cases(path: Path = CASES) -> tuple[EvalCase, ...]:
    return TypeAdapter(tuple[EvalCase, ...]).validate_python(yaml.safe_load(path.read_text(encoding="utf-8")))


def judge(seen: Observed) -> Iterator[Verdict]:
    for check in CHECKS:
        yield Verdict(case=seen.case.id, check=check.__name__, problem=check(seen))


def evaluate(cases: Iterable[EvalCase], script_model: str, environ: Mapping[str, str]) -> tuple[Verdict, ...]:
    return tuple(verdict for case in cases for verdict in judge(observe(case, script_model, environ)))


def observe(case: EvalCase, script_model: str, environ: Mapping[str, str]) -> Observed:
    """Run one case. Whatever the environment says, it stays in a folder of its own, which is gone afterwards."""
    renders: list[str] = []
    with TemporaryDirectory(prefix="studio-eval-") as folder:
        policy_file = Path(folder, "rules.yaml")
        rules = load_rules().model_dump(mode="json") | dict(case.rules)
        policy_file.write_text(yaml.safe_dump(rules), encoding="utf-8")
        settings = Settings(
            database_url=f"sqlite:///{folder}/eval.db",
            policy_file=policy_file,
            embedding_profile="mock",
            redis_url=None,
            s3_bucket=None,
            otlp_endpoint=None,
        )
        dispatcher = InlineDispatcher()
        with open_container(settings, environ, dispatcher) as studio:
            dispatcher.connect(
                Hands(
                    advance=studio.runner.advance,
                    render=lambda job_id, _: renders.append(job_id),
                    compensate=studio.compensator.carry_out,
                    recover=lambda: None,
                )
            )
            request = NewRun(
                brief=case.brief,
                script_model=script_model,
                video_model=studio.catalog.video[0].config(),
                auto_approve_script=case.auto_approve_script,
            )
            sources = [SourceFile(name=name, data=text.encode()) for name, text in case.sources.items()]
            run_id = studio.service.start(request, sources, actor="evals").id
            dispatcher.drain()
            try:
                script = studio.store.get_script(run_id).model_dump(mode="json")
            except RecordNotFound:
                script = None
            return Observed(
                case=case,
                run=studio.store.get_run(run_id),
                script=script,
                evidence=studio.store.list_evidence(run_id),
                approval=studio.store.latest_approval(run_id),
                renders_asked_for=len(renders),
            )
