<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-3@f0c0002 -->
## Summary
This change adds a versioned YAML policy package under `src/studio/policy` and exports its rules, text matching, engine protocol, YAML engine, and OPA request/response models from `studio.policy`. The studio owner and operators can load, replace, and evaluate policy rules offline, receiving one decision that lists every rule violation. Documentation records the four rules, both JSON shapes, and reference Rego that is not used in v1.

## Behaviour
1. Given the packaged `src/studio/policy/rules.yaml`, when read as YAML, then it contains `version: "1"`, `max_scenes: 12`, `max_render_cost_usd: 25`, `auto_approve_budget_usd: 5`, and `disallowed_terms` `[gore, graphic violence, deepfake]`.
2. Given the packaged default rules path, when `load_rules()` is called without a path, then it returns `PolicyRules` with version `"1"`, 12 maximum scenes, render-cost maximum `Decimal("25")`, auto-approve budget `Decimal("5")`, and disallowed terms `("gore", "graphic violence", "deepfake")`.
3. Given a valid alternate rules file with different values, when `load_rules(path)` is called, then it returns a `PolicyRules` built from that file rather than the packaged defaults.
4. Given a rules mapping with an unknown key, when `load_rules` loads it, then it raises a Pydantic validation error.
5. Given a rules mapping missing a required key, when `load_rules` loads it, then it raises a Pydantic validation error.
6. Given a rules mapping with `max_scenes` less than 1, when `load_rules` loads it, then it raises a Pydantic validation error.
7. Given a rules mapping with a `disallowed_terms` entry whose `plain` form is empty, when `load_rules` loads it, then it raises a Pydantic validation error.
8. Given a rules mapping whose `auto_approve_budget_usd` is greater than `max_render_cost_usd`, when `load_rules` loads it, then it raises a Pydantic validation error.
9. Given empty text, when `plain` is called, then it returns `""`.
10. Given empty text, when `has_term` is called with a non-empty term, then it returns `False`.
11. Given text containing upper/lower case, accents, invisible characters, full-width letters, line breaks, hyphens, underscores, and repeated punctuation, when `plain` is called, then accents and invisible characters are removed, case is folded, full-width letters are normalized, every run of non-word/underscore characters becomes one space, and leading/trailing spaces are stripped.
12. Given text and a term that differ only by case, accents, invisible characters, full-width forms, line breaks, hyphens, underscores, or punctuation, when `has_term` is called, then it returns `True`.
13. Given text `Gregore` or `gorey` and term `gore`, when `has_term` is called, then it returns `False`.
14. Given a term written in Chinese or Japanese characters occurring inside a sentence with no spaces, when `has_term` is called, then it returns `True`.
15. Given text `axb` and term `a.b`, when `has_term` is called, then the dot is treated literally rather than as a wildcard and the result is `False`.
16. Given `studio.policy`, when imported, then `DEFAULT_RULES`, `OpaInput`, `OpaResult`, `PolicyEngine`, `PolicyRules`, `YamlPolicyEngine`, and `load_rules` are accessible.
17. Given a `PolicyInput` that violates no rule, when `YamlPolicyEngine.evaluate` is called, then `allow` is `True`, `violations` is empty, and `policy_version` equals the engine rules version.
18. Given a `PolicyInput`, when `YamlPolicyEngine.evaluate` is called, then `estimated_render_cost_usd` equals the sum of each scene's `duration_seconds` multiplied by `video_model.cost_per_second_usd`.
19. Given a `PolicyInput` with exactly 12 scenes and no other violation, when evaluated, then there is no `max_scenes` violation.
20. Given a script with 13 scenes, when evaluated, then there is a `max_scenes` violation whose message is `13 scenes; the most is 12`.
21. Given `auto_approve_script` is `False` and the estimated render cost is exactly `$25`, when evaluated, then there is no `max_render_cost` violation.
22. Given `auto_approve_script` is `False` and the estimated render cost is `$28.80`, when evaluated, then there is a `max_render_cost` violation whose message is `rendering costs about $28.80; the most is $25`.
23. Given `auto_approve_script` is `True` and the estimated render cost is exactly `$5`, when evaluated, then there is no `auto_approve_budget` violation.
24. Given `auto_approve_script` is `True` and the estimated render cost is `$5.40`, when evaluated, then `allow` is `False` and there is an `auto_approve_budget` violation whose message is `rendering costs about $5.40; without an approval the most is $5`.
25. Given `auto_approve_script` is `False` and the estimated render cost is `$5.40`, when evaluated, then there is no `auto_approve_budget` violation.
26. Given a disallowed term in the script title, logline, a character name or description, or a scene title, prompt, or narration, when evaluated, then the result contains a `disallowed_term` violation with message `the title has the term '<term>'`, `the logline has the term '<term>'`, `character <id> has the term '<term>'`, or `scene <id> has the term '<term>'` respectively.
27. Given a disallowed term only inside a quoted evidence `quote`, when evaluated, then there is no `disallowed_term` violation for that evidence.
28. Given multiple matching disallowed terms or multiple matching disallowed locations, when evaluated, then all matching `disallowed_term` violations are returned rather than only the first.
29. Given a `PolicyInput` violating all four rules, when evaluated, then `allow` is `False` and the violation rules appear in order `max_scenes`, `max_render_cost`, `auto_approve_budget`, `disallowed_term`.
30. Given `tests/fixtures/opa/input.json`, when parsed with `OpaInput`, then it is accepted and `OpaInput.input` equals `make_policy_input()`.
31. Given an `OpaInput` built from `make_policy_input()`, when serialized to JSON, then the document has one top-level key `input`.
32. Given `tests/fixtures/opa/result.json` containing `{"result":{"allow":true,"violations":[],"policy_version":"1","estimated_render_cost_usd":0.4}}`, when parsed with `OpaResult`, then `OpaResult.result` is a `PolicyDecision` with `allow` `True`, no violations, policy version `"1"`, and estimated render cost `Decimal("0.4")`.
33. Given an OPA response containing `result` plus additional top-level server keys, when parsed with `OpaResult`, then the extra keys are ignored and the response is accepted.
34. Given `{}`, when parsed with `OpaResult`, then it raises a Pydantic validation error.
35. Given `docs/policy.md`, when read, then it documents the four rules, the `OpaInput` request shape, the `OpaResult` response shape, and Rego `package studio.policy` marked as not used in v1.
36. Given `tests/policy/test_text.py`, `tests/policy/test_rules.py`, `tests/policy/test_yaml_engine.py`, `tests/policy/test_opa.py`, and the OPA fixtures, when pytest runs offline, then the new policy tests pass.
37. Given the pre-existing test suite, when pytest runs, then all existing tests still pass.

## Interfaces
- Existing domain types are used without change: `studio.domain.PolicyInput` (`run_id: str`, `script: FilmScript`, `video_model: VideoModelConfig`, `auto_approve_script: bool`), `studio.domain.PolicyDecision`, `studio.domain.PolicyViolation`, `DomainModel`, `Text`, and `UsdAmount`.

- `src/studio/policy/rules.yaml`: packaged policy file with `version: "1"`, `max_scenes: 12`, `max_render_cost_usd: 25`, `auto_approve_budget_usd: 5`, `disallowed_terms: [gore, graphic violence, deepfake]`, and a comment for each rule.

- `src/studio/policy/text.py`:
  - `def plain(text: str) -> str`
  - `def has_term(text: str, term: str) -> bool`

- `src/studio/policy/rules.py`:
  - `class PolicyRules(DomainModel)` with fields:
    - `version: Text`
    - `max_scenes: int` constrained to `>= 1`
    - `max_render_cost_usd: UsdAmount`
    - `auto_approve_budget_usd: UsdAmount`
    - `disallowed_terms: tuple[str, ...]`
  - `PolicyRules` forbids unknown keys, refuses any disallowed term whose `plain` form is empty, and refuses `auto_approve_budget_usd > max_render_cost_usd`.
  - `DEFAULT_RULES: Path` points to `rules.yaml` beside `rules.py`.
  - `def load_rules(path: Path = DEFAULT_RULES) -> PolicyRules`

- `src/studio/policy/engine.py`:
  - `class PolicyEngine(Protocol):`
    - `def evaluate(self, policy_input: PolicyInput) -> PolicyDecision: ...`

- `src/studio/policy/yaml_engine.py`:
  - Four pure check functions with signature `(rules: PolicyRules, asked: PolicyInput) -> Iterator[PolicyViolation]`, exposed in `CHECKS` in this order: `max_scenes`, `max_render_cost`, `auto_approve_budget`, `disallowed_term`.
  - `CHECKS: tuple[Callable[[PolicyRules, PolicyInput], Iterator[PolicyViolation]], ...]`
  - `class YamlPolicyEngine:`
    - `def __init__(self, rules: PolicyRules) -> None`
    - `def evaluate(self, policy_input: PolicyInput) -> PolicyDecision`

- `src/studio/policy/opa.py`:
  - Pydantic model `OpaInput` with field `input: PolicyInput`, used as the body of `POST /v1/data/studio/policy/decision`.
  - Pydantic model `OpaResult` with field `result: PolicyDecision`; top-level extra server keys are ignored and `{}` is refused.

- `src/studio/policy/__init__.py` exports exactly: `DEFAULT_RULES`, `OpaInput`, `OpaResult`, `PolicyEngine`, `PolicyRules`, `YamlPolicyEngine`, `load_rules`.

- `docs/policy.md` documents the four rules, the OPA request and response JSON shapes, and the same rules in Rego under `package studio.policy`, marked as not used in v1.

- `pyproject.toml` adds runtime dependency `pyyaml==6.0.5` and dev dependency `types-pyyaml==6.0.12.20261226`.

## Out of scope
- Running an OPA sidecar or depending on a live OPA server in v1; the Rego is reference documentation only.
- Wiring policy decisions into the graph, worker, API, UI, or approval flow; this change provides the engine and contract only, not an HTTP route.
- Additional policy rules, per-user policies, or a policy-editing UI beyond the four named rules.
- Changes to domain models, `RunStore`, migrations, workflow code, or the browser contract.

## Open questions
None.
