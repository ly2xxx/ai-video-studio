<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-3@3e7d3c3 -->
## Approach
Add a small `studio.policy` package in three reviewable steps: packaged rules plus Unicode text matching, then the ordered YAML engine plus OPA wrapper models and exports, then documentation. Each phase carries its own tests and its own offline pytest command, with existing domain/store tests frozen.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| The policy package supplies the approved `rules.yaml` with its four limits and disallowed terms, and `load_rules` refuses unknown keys, an empty normalized term and an auto-approve budget above the maximum. | 1–8 | Phase 1 |
| Text matching normalizes case, accents, invisible and full-width characters, line breaks and punctuation; it finds whole terms in Latin and Chinese/Japanese text, treats a term literally rather than as a pattern, and leaves `Gregore` and `gorey` alone. | 9–15 | Phase 1 |
| `YamlPolicyEngine` applies all four checks in order, returns all violations together, allows each limit at its boundary, formats amounts with `:f`, checks title, logline, characters and scenes but not quoted evidence, and denies an auto-approve run above budget instead of sending it to a person. | 17–29 | Phase 2 |
| `DEFAULT_RULES`, `OpaInput`, `OpaResult`, `PolicyEngine`, `PolicyRules`, `YamlPolicyEngine` and `load_rules` are exported from `studio.policy`; the OPA result ignores extra server keys, refuses `{}`, and accepts the approved OPA response fixture. | 16, 30–34 | Phase 2 |
| `docs/policy.md` documents the four rules, both JSON shapes and the same rules in Rego marked as not used in v1; the new policy tests cover text, rules, the YAML engine and OPA fixtures. | 35–36 | Phases 1–3 |
| The existing tests still pass. | 37 | Final verification (all phases) |

## Phase 1: Rules and text

<!-- phase: 1 -->
<!-- targets: pyproject.toml, uv.lock, src/studio/policy/__init__.py, src/studio/policy/rules.yaml, src/studio/policy/text.py, src/studio/policy/rules.py, tests/policy/__init__.py, tests/policy/test_text.py, tests/policy/test_rules.py -->
<!-- frozen: tests/builders.py, tests/conftest.py, tests/domain/**, tests/store/**, tests/test_ci.py, tests/test_skeleton.py, src/studio/domain/**, src/studio/store/**, src/studio/settings.py, migrations/**, frontend/**, package.json, package-lock.json, contracts/** -->

**Goal:** The packaged policy file loads through `PolicyRules`/`load_rules` with the required refusals, and `plain`/`has_term` normalize and match text exactly as specified.

**Changes:**
- `pyproject.toml`: add `"pyyaml==6.0.5"` to `[project].dependencies` and `"types-pyyaml==6.0.12.20261226"` to `[dependency-groups].dev`.
- `uv.lock`: update by running `uv lock` after the `pyproject.toml` edit so it pins `pyyaml==6.0.5` and `types-pyyaml==6.0.12.20261226`; do not hand-edit.
- `src/studio/policy/__init__.py`: create with only a module docstring; package exports are added in Phase 2.
- `src/studio/policy/rules.yaml`: create exactly:
  ```yaml
  # The policy document version.
  version: "1"
  # A script may not have more scenes than this.
  max_scenes: 12
  # Rendering a non-auto-approved script may cost at most this many US dollars.
  max_render_cost_usd: 25
  # An auto-approved script may cost at most this many US dollars without a person.
  auto_approve_budget_usd: 5
  # Terms refused in the script title, logline, characters and scenes.
  disallowed_terms:
    - gore
    - graphic violence
    - deepfake
  ```
- `src/studio/policy/text.py`: implement:
  ```python
  import re
  import unicodedata

  _NOT_WORD = re.compile(r"[\W_]+")
  _WORD_CHARACTER = r"[^\W\u3040-\u30ff\u3400-\u9fff]"

  def plain(text: str) -> str:
      decomposed = unicodedata.normalize("NFKD", text)
      visible = "".join(
          character
          for character in decomposed
          if unicodedata.category(character) not in {"Mn", "Cf"}
      )
      return _NOT_WORD.sub(" ", visible.casefold()).strip()

  def has_term(text: str, term: str) -> bool:
      needle = plain(term)
      if not needle:
          return False
      pattern = rf"(?<!{_WORD_CHARACTER}){re.escape(needle)}(?!{_WORD_CHARACTER})"
      return re.search(pattern, plain(text)) is not None
  ```
- `src/studio/policy/rules.py`: implement:
  ```python
  from pathlib import Path
  from typing import Self

  import yaml
  from pydantic import Field, field_validator, model_validator

  from studio.domain import DomainModel, Text, UsdAmount
  from studio.policy.text import plain

  DEFAULT_RULES: Path = Path(__file__).with_name("rules.yaml")

  class PolicyRules(DomainModel):
      version: Text
      max_scenes: int = Field(ge=1)
      max_render_cost_usd: UsdAmount
      auto_approve_budget_usd: UsdAmount
      disallowed_terms: tuple[str, ...]

      @field_validator("disallowed_terms")
      @classmethod
      def _terms_must_survive_plain(cls, terms: tuple[str, ...]) -> tuple[str, ...]:
          for term in terms:
              if not plain(term):
                  raise ValueError("a disallowed term must not be empty once normalized")
          return terms

      @model_validator(mode="after")
      def _budget_within_maximum(self) -> Self:
          if self.auto_approve_budget_usd > self.max_render_cost_usd:
              raise ValueError("auto_approve_budget_usd must not exceed max_render_cost_usd")
          return self

  def load_rules(path: Path = DEFAULT_RULES) -> PolicyRules:
      data = yaml.safe_load(path.read_text(encoding="utf-8"))
      return PolicyRules.model_validate(data)
  ```
- `tests/policy/__init__.py`: create empty.
- All new test functions are annotated `-> None`; file-writing tests use `tmp_path: Path`.

**Definition of done:**
- [ ] `tests/policy/test_text.py::test_plain_is_empty_for_empty_text`: `assert plain("") == ""` (spec 9).
- [ ] `tests/policy/test_text.py::test_has_term_is_false_for_empty_text`: `assert has_term("", "gore") is False` (spec 10).
- [ ] `tests/policy/test_text.py::test_plain_normalizes_case_accents_invisible_fullwidth_and_punctuation`: input `"  ÀÉ  \u200bＧＯＲＥ\nfoo__bar---baz!!!  "`; assert `plain(...) == "ae gore foo bar baz"` (spec 11).
- [ ] `tests/policy/test_text.py::test_has_term_matches_after_normalization`: parameterized `(text, term)` pairs `("GORE", "gore")`, `("góre", "gore")`, `("go\u200bre", "gore")`, `("ＧＯＲＥ", "gore")`, `("graphic__violence!!!", "graphic violence")`, `("go-re", "go re")`; each `has_term(...) is True` (spec 12).
- [ ] `tests/policy/test_text.py::test_has_term_leaves_gregore_and_gorey_alone`: parameterized `"Gregore"` and `"gorey"`; each `has_term(text, "gore") is False` (spec 13).
- [ ] `tests/policy/test_text.py::test_has_term_finds_chinese_and_japanese_terms_inside_sentences`: `has_term("这是一个恐怖场景", "恐怖") is True` and `has_term("彼はゴアを見た", "ゴア") is True` (spec 14).
- [ ] `tests/policy/test_text.py::test_has_term_treats_term_literally`: `has_term("axb", "a.b") is False` (spec 15).
- [ ] `tests/policy/test_rules.py::test_packaged_yaml_has_approved_values`: `yaml.safe_load(DEFAULT_RULES.read_text(encoding="utf-8")) == {"version": "1", "max_scenes": 12, "max_render_cost_usd": 25, "auto_approve_budget_usd": 5, "disallowed_terms": ["gore", "graphic violence", "deepfake"]}` (spec 1).
- [ ] `tests/policy/test_rules.py::test_load_rules_defaults`: `rules = load_rules()`; assert version `"1"`, `max_scenes == 12`, `max_render_cost_usd == Decimal("25")`, `auto_approve_budget_usd == Decimal("5")`, `disallowed_terms == ("gore", "graphic violence", "deepfake")` (spec 2).
- [ ] `tests/policy/test_rules.py::test_load_rules_uses_alternate_file`: write YAML with version `"2"`, `max_scenes: 3`, `max_render_cost_usd: 10`, `auto_approve_budget_usd: 2`, `disallowed_terms: [spoilers]` under `tmp_path`; assert `load_rules(path)` returns those values (spec 3).
- [ ] `tests/policy/test_rules.py::test_load_rules_refuses_unknown_key`: valid mapping plus `surprise: 1`; `pytest.raises(ValidationError)` (spec 4).
- [ ] `tests/policy/test_rules.py::test_load_rules_refuses_missing_key`: remove `max_scenes`; `pytest.raises(ValidationError)` (spec 5).
- [ ] `tests/policy/test_rules.py::test_load_rules_refuses_max_scenes_below_one`: set `max_scenes: 0`; `pytest.raises(ValidationError)` (spec 6).
- [ ] `tests/policy/test_rules.py::test_load_rules_refuses_empty_normalized_term`: set `disallowed_terms: ["!!!"]`; `pytest.raises(ValidationError)` (spec 7).
- [ ] `tests/policy/test_rules.py::test_load_rules_refuses_auto_budget_above_max`: set `max_render_cost_usd: 10`, `auto_approve_budget_usd: 11`; `pytest.raises(ValidationError)` (spec 8).
- [ ] Tests use pytest `tmp_path` for alternate YAML files; no servers, threads or external cleanup fixtures are created.

**Verify:**
```bash
python -m pytest tests/policy/test_text.py tests/policy/test_rules.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: Ordered YAML engine, OPA shapes and exports

<!-- phase: 2 -->
<!-- targets: src/studio/policy/__init__.py, src/studio/policy/engine.py, src/studio/policy/yaml_engine.py, src/studio/policy/opa.py, tests/policy/test_yaml_engine.py, tests/policy/test_opa.py, tests/fixtures/opa/input.json, tests/fixtures/opa/result.json -->
<!-- frozen: src/studio/policy/rules.yaml, src/studio/policy/text.py, src/studio/policy/rules.py, tests/policy/test_text.py, tests/policy/test_rules.py, tests/builders.py, tests/conftest.py, tests/domain/**, tests/store/**, tests/test_ci.py, tests/test_skeleton.py, src/studio/domain/**, src/studio/store/**, src/studio/settings.py, migrations/**, frontend/**, package.json, package-lock.json, contracts/** -->

**Goal:** A caller can import the approved names from `studio.policy`, evaluate a `PolicyInput` through all four ordered checks, and parse/serialize the approved OPA request and response shapes.

**Changes:**
- `src/studio/policy/engine.py`: create:
  ```python
  from typing import Protocol

  from studio.domain import PolicyDecision, PolicyInput

  class PolicyEngine(Protocol):
      def evaluate(self, policy_input: PolicyInput) -> PolicyDecision: ...
  ```
- `src/studio/policy/yaml_engine.py`: create:
  ```python
  from collections.abc import Callable, Iterator
  from decimal import Decimal

  from studio.domain import FilmScript, PolicyDecision, PolicyInput, PolicyViolation
  from studio.policy.rules import PolicyRules
  from studio.policy.text import has_term

  def _estimated_render_cost(asked: PolicyInput) -> Decimal:
      return sum(
          (
              Decimal(str(scene.duration_seconds)) * asked.video_model.cost_per_second_usd
              for scene in asked.script.scenes
          ),
          Decimal("0"),
      )

  def max_scenes(rules: PolicyRules, asked: PolicyInput) -> Iterator[PolicyViolation]:
      scene_count = len(asked.script.scenes)
      if scene_count > rules.max_scenes:
          yield PolicyViolation(
              rule="max_scenes",
              message=f"{scene_count} scenes; the most is {rules.max_scenes}",
          )

  def max_render_cost(rules: PolicyRules, asked: PolicyInput) -> Iterator[PolicyViolation]:
      estimated = _estimated_render_cost(asked)
      if estimated > rules.max_render_cost_usd:
          yield PolicyViolation(
              rule="max_render_cost",
              message=f"rendering costs about ${estimated:f}; the most is ${rules.max_render_cost_usd:f}",
          )

  def auto_approve_budget(rules: PolicyRules, asked: PolicyInput) -> Iterator[PolicyViolation]:
      estimated = _estimated_render_cost(asked)
      if asked.auto_approve_script and estimated > rules.auto_approve_budget_usd:
          yield PolicyViolation(
              rule="auto_approve_budget",
              message=(
                  f"rendering costs about ${estimated:f}; "
                  f"without an approval the most is ${rules.auto_approve_budget_usd:f}"
              ),
          )

  def _term_locations(script: FilmScript) -> Iterator[tuple[str, tuple[str, ...]]]:
      yield "the title", (script.title,)
      yield "the logline", (script.logline,)
      for character in script.characters:
          yield f"character {character.id}", (character.name, character.description)
      for scene in script.scenes:
          yield f"scene {scene.id}", (scene.title, scene.prompt, scene.narration)

  def disallowed_term(rules: PolicyRules, asked: PolicyInput) -> Iterator[PolicyViolation]:
      for location, fields in _term_locations(asked.script):
          for term in rules.disallowed_terms:
              if any(has_term(field, term) for field in fields):
                  yield PolicyViolation(
                      rule="disallowed_term",
                      message=f"{location} has the term '{term}'",
                  )

  CHECKS: tuple[
      Callable[[PolicyRules, PolicyInput], Iterator[PolicyViolation]], ...
  ] = (max_scenes, max_render_cost, auto_approve_budget, disallowed_term)

  class YamlPolicyEngine:
      def __init__(self, rules: PolicyRules) -> None:
          self.rules = rules

      def evaluate(self, policy_input: PolicyInput) -> PolicyDecision:
          violations = tuple(
              violation
              for check in CHECKS
              for violation in check(self.rules, policy_input)
          )
          return PolicyDecision(
              allow=not violations,
              violations=violations,
              policy_version=self.rules.version,
              estimated_render_cost_usd=_estimated_render_cost(policy_input),
          )
  ```
  Do not inspect `script.evidence` or `EvidenceRef.quote` in `disallowed_term`.
- `src/studio/policy/opa.py`: create:
  ```python
  from pydantic import BaseModel, ConfigDict

  from studio.domain import PolicyDecision, PolicyInput

  class OpaInput(BaseModel):
      input: PolicyInput

  class OpaResult(BaseModel):
      model_config = ConfigDict(extra="ignore")

      result: PolicyDecision
  ```
- `src/studio/policy/__init__.py`: replace the Phase 1 docstring-only file with:
  ```python
  from studio.policy.engine import PolicyEngine
  from studio.policy.opa import OpaInput, OpaResult
  from studio.policy.rules import DEFAULT_RULES, PolicyRules, load_rules
  from studio.policy.yaml_engine import YamlPolicyEngine

  __all__ = [
      "DEFAULT_RULES",
      "OpaInput",
      "OpaResult",
      "PolicyEngine",
      "PolicyRules",
      "YamlPolicyEngine",
      "load_rules",
  ]
  ```
- `tests/fixtures/opa/input.json`: create the `OpaInput` body for `make_policy_input()`:
  ```json
  {
    "input": {
      "run_id": "0123456789abcdef0123456789abcdef",
      "script": {
        "version": 1,
        "title": "The Slow Road",
        "logline": "A snail crosses a road.",
        "characters": [
          {"id": "snail", "name": "Sam", "description": "A snail with an orange shell."}
        ],
        "scenes": [
          {
            "id": "s01",
            "title": "The road",
            "prompt": "A snail crosses a road at dawn.",
            "narration": "Sam sets off early.",
            "duration_seconds": 8,
            "character_ids": ["snail"],
            "evidence_ids": ["e1"]
          }
        ],
        "evidence": [
          {
            "id": "e1",
            "source_name": "snails.md",
            "chunk_id": "c1",
            "quote": "Snails are slow.",
            "score": 0.9
          }
        ]
      },
      "video_model": {
        "profile": "mock",
        "provider": "mock",
        "model": "mock-video",
        "resolution": "1280x720",
        "cost_per_second_usd": 0.05
      },
      "auto_approve_script": false
    }
  }
  ```
- `tests/fixtures/opa/result.json`: create exactly:
  ```json
  {
    "result": {
      "allow": true,
      "violations": [],
      "policy_version": "1",
      "estimated_render_cost_usd": 0.4
    }
  }
  ```
- All new test functions are annotated `-> None`.

**Definition of done:**
- [ ] `tests/policy/test_yaml_engine.py::test_clean_input_allows_and_uses_rules_version`: use a `PolicyRules(version="7", ...)` with no violations; assert `decision.allow is True`, `decision.violations == ()`, `decision.policy_version == "7"` (spec 17).
- [ ] `tests/policy/test_yaml_engine.py::test_estimated_cost_sums_every_scene`: two scenes with `duration_seconds` 8 and 2 at `cost_per_second_usd=Decimal("0.05")`; assert `decision.estimated_render_cost_usd == Decimal("0.50")` (spec 18).
- [ ] `tests/policy/test_yaml_engine.py::test_scene_limit_allows_exactly_twelve_and_reports_thirteen`: build 12 and 13 scenes with `make_scene(id=f"s{i:02d}")`; 12 scenes gives no `max_scenes`; 13 scenes gives `rule == "max_scenes"` and `message == "13 scenes; the most is 12"` (specs 19–20).
- [ ] `tests/policy/test_yaml_engine.py::test_render_cost_allows_exactly_twenty_five_and_reports_above`: `auto_approve_script=False`; one `make_scene(duration_seconds=10)` with `cost_per_second_usd=Decimal("2.50")` gives no `max_render_cost`; one `make_scene(duration_seconds=10)` with `Decimal("2.88")` gives `message == "rendering costs about $28.80; the most is $25"` (specs 21–22).
- [ ] `tests/policy/test_yaml_engine.py::test_auto_approve_budget_boundary_above_and_disabled`: `auto_approve_script=True`, `make_scene(duration_seconds=10)`, `cost_per_second_usd=Decimal("0.50")` gives no `auto_approve_budget`; `Decimal("0.54")` gives `allow is False` and message `"rendering costs about $5.40; without an approval the most is $5"`; with `auto_approve_script=False` at `$5.40` there is no `auto_approve_budget` (specs 23–25).
- [ ] `tests/policy/test_yaml_engine.py::test_disallowed_term_in_each_location`: parameterized cases put `"Gore"`/`"gore"` into script title, logline, character name, character description, scene title, scene prompt and scene narration; assert the exact messages `the title has the term 'gore'`, `the logline has the term 'gore'`, `character snail has the term 'gore'`, `scene s01 has the term 'gore'` as appropriate (spec 26).
- [ ] `tests/policy/test_yaml_engine.py::test_evidence_quote_is_not_checked`: `make_evidence(quote="gore")` appears in `script.evidence`; assert no `disallowed_term` violation and `allow is True` (spec 27).
- [ ] `tests/policy/test_yaml_engine.py::test_all_matching_terms_and_locations_are_returned`: title `"gore"`, logline `"deepfake"`, character description `"graphic violence"`, scene narration `"gore and deepfake"`; assert the set of `disallowed_term` messages is exactly `{"the title has the term 'gore'", "the logline has the term 'deepfake'", "character snail has the term 'graphic violence'", "scene s01 has the term 'gore'", "scene s01 has the term 'deepfake'"}` (spec 28).
- [ ] `tests/policy/test_yaml_engine.py::test_all_four_rules_report_in_order`: 13 scenes, each `duration_seconds=10` and `cost_per_second_usd=Decimal("0.50")`, `auto_approve_script=True`, title containing `"gore"`; assert `allow is False` and `[violation.rule for violation in decision.violations] == ["max_scenes", "max_render_cost", "auto_approve_budget", "disallowed_term"]` (spec 29).
- [ ] `tests/policy/test_opa.py::test_opa_input_fixture_parses_to_make_policy_input`: read `tests/fixtures/opa/input.json` with `OpaInput.model_validate_json`; assert `parsed.input == make_policy_input()` (spec 30).
- [ ] `tests/policy/test_opa.py::test_opa_input_serializes_with_only_input_key`: `OpaInput(input=make_policy_input()).model_dump(mode="json")`; assert `list(payload) == ["input"]` (spec 31).
- [ ] `tests/policy/test_opa.py::test_opa_result_fixture_parses`: read `tests/fixtures/opa/result.json` with `OpaResult.model_validate_json`; assert `allow is True`, `violations == ()`, `policy_version == "1"`, `estimated_render_cost_usd == Decimal("0.4")` (spec 32).
- [ ] `tests/policy/test_opa.py::test_opa_result_ignores_extra_top_level_keys`: validate `{"result": make_decision().model_dump(mode="json"), "server_metric": 1}`; assert accepted and `parsed.result == make_decision()` (spec 33).
- [ ] `tests/policy/test_opa.py::test_opa_result_refuses_empty_object`: `pytest.raises(ValidationError)` around `OpaResult.model_validate({})` (spec 34).
- [ ] `tests/policy/test_opa.py::test_policy_package_exports_exact_names`: import `studio.policy`; assert `set(studio.policy.__all__) == {"DEFAULT_RULES", "OpaInput", "OpaResult", "PolicyEngine", "PolicyRules", "YamlPolicyEngine", "load_rules"}` and each name is an attribute (spec 16).
- [ ] Tests use only in-process `YamlPolicyEngine`, Pydantic models and fixture files; no server, thread, Redis or OPA process is started.

**Verify:**
```bash
python -m pytest tests/policy/test_yaml_engine.py tests/policy/test_opa.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: Policy documentation

<!-- phase: 3 -->
<!-- targets: docs/policy.md, tests/policy/test_docs.py -->
<!-- frozen: src/studio/policy/**, tests/policy/test_text.py, tests/policy/test_rules.py, tests/policy/test_yaml_engine.py, tests/policy/test_opa.py, tests/fixtures/opa/**, tests/builders.py, tests/conftest.py, tests/domain/**, tests/store/**, tests/test_ci.py, tests/test_skeleton.py, src/studio/domain/**, src/studio/store/**, src/studio/settings.py, migrations/**, frontend/**, package.json, package-lock.json, contracts/** -->

**Goal:** `docs/policy.md` documents the four rules, both OPA JSON shapes and reference Rego, and a new test proves the document keeps those required sections.

**Changes:**
- `docs/policy.md`: add a document with these exact sections and content:
  - `# Policy engine`: explains that v1 evaluates rules offline through `YamlPolicyEngine`; no OPA sidecar is used.
  - `## Rules`: lists `max_scenes` (default 12), `max_render_cost_usd` (default `$25`), `auto_approve_budget_usd` (default `$5`, only when `auto_approve_script` is true, denied rather than sent to a person), and `disallowed_terms` (`gore`, `graphic violence`, `deepfake`). State that disallowed terms are checked in title, logline, character name/description, and scene title/prompt/narration, but never in quoted evidence.
  - `## OPA request`: include `POST /v1/data/studio/policy/decision` and a JSON code block with one top-level `"input"` key containing a `PolicyInput` example.
  - `## OPA response`: include a JSON code block with one top-level `"result"` key containing `allow`, `violations`, `policy_version` and `estimated_render_cost_usd`; note that extra top-level server keys are ignored and `{}` is refused.
  - `## Reference Rego (not used in v1)`: include a fenced `rego` block beginning `package studio.policy`, with the same four checks represented in Rego, and the sentence `Not used in v1.`
- `tests/policy/test_docs.py`: create one test:
  ```python
  from pathlib import Path

  def test_policy_doc_documents_rules_json_shapes_and_rego() -> None:
      text = Path("docs/policy.md").read_text(encoding="utf-8")
      for needle in (
          "max_scenes",
          "max_render_cost_usd",
          "auto_approve_budget_usd",
          "disallowed_terms",
          "POST /v1/data/studio/policy/decision",
          '"input"',
          '"result"',
          "estimated_render_cost_usd",
          "package studio.policy",
          "Not used in v1",
      ):
          assert needle in text
  ```

**Definition of done:**
- [ ] `tests/policy/test_docs.py::test_policy_doc_documents_rules_json_shapes_and_rego`: reads `docs/policy.md` from the repository root and asserts every required substring listed above (spec 35).
- [ ] No source or existing test file is modified; the feature-level final verification (run by the pipeline after all phases) runs `python -m pytest -q && npm test` and passes, proving specs 36–37 with the new policy tests plus the pre-existing suite.

**Verify:**
```bash
python -m pytest tests/policy/test_docs.py -v
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- Unicode normalization or lookaround boundaries can make `has_term` too broad or too narrow; Phase 1’s `test_text.py` covers accents, invisible characters, full-width forms, CJK, `Gregore`, `gorey`, and literal dots.
- Pydantic extra-key or validator behavior can differ from expectations; Phase 1’s `test_rules.py` proves unknown keys, missing keys, scene minimum, empty normalized terms, and budget ordering.
- Amount formatting and check ordering can drift; Phase 2’s boundary and all-four-rules tests assert exact messages and the `CHECKS` tuple order.
- OPA response wrappers can accidentally reject real server envelopes or accept `{}`; Phase 2’s `test_opa.py` proves extra-key tolerance, empty-object refusal, fixture parsing, and one-key request serialization.
- Documentation can drift from the contract; Phase 3’s doc test asserts the four rule names, both JSON top-level keys, the endpoint, and the “not used in v1” Rego marker.
- `uv.lock` can fall out of sync with `pyproject.toml`; the Phase 1 dependency change must update it so `uv sync --locked` succeeds in every later Verify block and the final verification.

## Open questions
None.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/003-agentos-piece-3-policy-engine/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/003-agentos-piece-3-policy-engine`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

