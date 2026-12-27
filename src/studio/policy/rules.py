"""The rules file, checked when it is loaded."""

from pathlib import Path
from typing import Annotated, Self

import yaml
from pydantic import AfterValidator, Field, model_validator

from studio.domain import DomainModel, Text, UsdAmount
from studio.policy.text import plain

DEFAULT_RULES = Path(__file__).with_name("rules.yaml")


def _has_a_word(term: str) -> str:
    if not plain(term):
        raise ValueError("a term needs a letter or a digit, or it would be found everywhere")
    return term


class PolicyRules(DomainModel):
    version: Text
    max_scenes: Annotated[int, Field(ge=1)]
    max_render_cost_usd: UsdAmount
    auto_approve_budget_usd: UsdAmount
    disallowed_terms: tuple[Annotated[str, AfterValidator(_has_a_word)], ...]

    @model_validator(mode="after")
    def _budget_is_within_the_maximum(self) -> Self:
        if self.auto_approve_budget_usd > self.max_render_cost_usd:
            raise ValueError("auto_approve_budget_usd is above max_render_cost_usd")
        return self


def load_rules(path: Path = DEFAULT_RULES) -> PolicyRules:
    return PolicyRules.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
