"""The JSON that an Open Policy Agent server takes and gives, so that one can replace the YAML engine later."""

from pydantic import ConfigDict

from studio.domain import DomainModel, PolicyDecision, PolicyInput


class OpaInput(DomainModel):
    """The body of `POST /v1/data/studio/policy/decision`."""

    input: PolicyInput


class OpaResult(DomainModel):
    """Its answer. A server without the policy answers `{}`, which is refused: no answer is not a yes."""

    model_config = ConfigDict(extra="ignore")  # a server may add its own keys, such as decision_id

    result: PolicyDecision
