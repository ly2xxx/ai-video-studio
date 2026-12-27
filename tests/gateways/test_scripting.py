import pytest
from pydantic import ValidationError

from studio.gateways.scripting import ScriptDraft
from tests.builders import make_draft, make_evidence, make_scene, make_script_request

KNOWN = tuple(make_evidence(id=evidence_id, quote=f"Quote of {evidence_id}.") for evidence_id in ("e1", "e2", "e3"))


def make_draft_citing(*evidence_ids: str) -> ScriptDraft:
    """One scene for each piece of evidence."""
    return make_draft(
        scenes=tuple(
            make_scene(id=f"s{number:02}", evidence_ids=(evidence_id,))
            for number, evidence_id in enumerate(evidence_ids, start=1)
        )
    )


def test_request_rejects_empty_evidence() -> None:
    with pytest.raises(ValidationError, match="evidence"):
        make_script_request(evidence=())


def test_request_rejects_version_zero() -> None:
    with pytest.raises(ValidationError, match="version"):
        make_script_request(version=0)


def test_a_draft_has_a_scene() -> None:
    with pytest.raises(ValidationError, match="scenes"):
        make_draft(scenes=())


def test_to_script_uses_request_version() -> None:
    assert make_draft().to_script(make_script_request(version=7)).version == 7


def test_to_script_keeps_cited_evidence_in_request_order() -> None:
    script = make_draft_citing("e3", "e1").to_script(make_script_request(evidence=KNOWN))
    assert script.evidence == (KNOWN[0], KNOWN[2])


def test_to_script_rejects_unknown_evidence() -> None:
    with pytest.raises(ValidationError, match="missing"):
        make_draft_citing("missing").to_script(make_script_request(evidence=KNOWN))


def test_a_scene_without_evidence_is_no_scene() -> None:
    answer = make_draft().model_dump_json().replace('"evidence_ids":["e1"]', '"evidence_ids":[]')
    with pytest.raises(ValidationError, match="evidence_ids"):
        ScriptDraft.model_validate_json(answer)
