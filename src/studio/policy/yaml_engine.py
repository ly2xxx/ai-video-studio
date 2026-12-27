"""The rules of the YAML file, one small function for each."""

from collections.abc import Callable, Iterator

from studio.domain import FilmScript, PolicyDecision, PolicyInput, PolicyViolation
from studio.policy.rules import PolicyRules
from studio.policy.text import has_term


class YamlPolicyEngine:
    def __init__(self, rules: PolicyRules) -> None:
        self._rules = rules

    def evaluate(self, policy_input: PolicyInput) -> PolicyDecision:
        """Every rule is asked, so that a person sees all the problems at once and not one after the other."""
        violations = tuple(violation for check in CHECKS for violation in check(self._rules, policy_input))
        return PolicyDecision(
            allow=not violations,
            violations=violations,
            policy_version=self._rules.version,
            estimated_render_cost_usd=policy_input.estimated_render_cost_usd,
        )


def _max_scenes(rules: PolicyRules, asked: PolicyInput) -> Iterator[PolicyViolation]:
    if (count := len(asked.script.scenes)) > rules.max_scenes:
        yield PolicyViolation(rule="max_scenes", message=f"{count} scenes; the most is {rules.max_scenes}")


def _max_render_cost(rules: PolicyRules, asked: PolicyInput) -> Iterator[PolicyViolation]:
    if (cost := asked.estimated_render_cost_usd) > rules.max_render_cost_usd:
        yield PolicyViolation(
            rule="max_render_cost",
            message=f"rendering costs about ${cost:f}; the most is ${rules.max_render_cost_usd:f}",
        )


def _auto_approve_budget(rules: PolicyRules, asked: PolicyInput) -> Iterator[PolicyViolation]:
    """A run nobody looks at is denied, not sent to a person: its owner asked for no questions."""
    cost, budget = asked.estimated_render_cost_usd, rules.auto_approve_budget_usd
    if asked.auto_approve_script and cost > budget:
        yield PolicyViolation(
            rule="auto_approve_budget",
            message=f"rendering costs about ${cost:f}; without an approval the most is ${budget:f}",
        )


def _disallowed_terms(rules: PolicyRules, asked: PolicyInput) -> Iterator[PolicyViolation]:
    for where, texts in _places(asked.script):
        for term in rules.disallowed_terms:
            if any(has_term(text, term) for text in texts):
                yield PolicyViolation(rule="disallowed_term", message=f"{where} has the term '{term}'")


def _places(script: FilmScript) -> Iterator[tuple[str, tuple[str, ...]]]:
    """What can be seen or heard in the film. Quoted evidence is not: a source may speak of anything."""
    yield "the title", (script.title,)
    yield "the logline", (script.logline,)
    for character in script.characters:
        yield f"character {character.id}", (character.name, character.description)
    for scene in script.scenes:
        yield f"scene {scene.id}", (scene.title, scene.prompt, scene.narration)


CHECKS: tuple[Callable[[PolicyRules, PolicyInput], Iterator[PolicyViolation]], ...] = (
    _max_scenes,
    _max_render_cost,
    _auto_approve_budget,
    _disallowed_terms,
)
