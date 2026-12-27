# Build log: 003-agentos-piece-3-policy-engine

## Phase 1: Rules and text

**Status:** done

**Files:** `pyproject.toml`, `uv.lock`, `src/studio/policy/__init__.py`, `src/studio/policy/rules.yaml`, `src/studio/policy/text.py`, `src/studio/policy/rules.py`, `tests/policy/__init__.py`, `tests/policy/test_text.py`, `tests/policy/test_rules.py`

**Built:** the studio's rules in a file, checked when it is loaded, and finding a term as whole words however it is written.

**Verify:** `python -m pytest tests/policy/test_text.py tests/policy/test_rules.py -v`: 23 passed

**Deviations:**
- The tests have names that say the rule, and mistakes in the file are one table. Every assertion of the plan is covered.
- `load_rules` and `DEFAULT_RULES` are imported from `studio.policy.rules` in the tests, because the package exports them from phase 2 on.

## Phase 2: Ordered YAML engine, OPA shapes and exports

**Status:** done

**Files:** `src/studio/policy/__init__.py`, `src/studio/policy/engine.py`, `src/studio/policy/yaml_engine.py`, `src/studio/policy/opa.py`, `tests/policy/test_yaml_engine.py`, `tests/policy/test_opa.py`, `tests/fixtures/opa/input.json`, `tests/fixtures/opa/result.json`

**Built:** an engine that asks all four rules and tells every problem at once, and the shapes of Open Policy Agent's question and answer.

**Verify:** `python -m pytest tests/policy/test_yaml_engine.py tests/policy/test_opa.py -v`: 23 passed

**Deviations:**
- The cost comes from `PolicyInput.estimated_render_cost_usd`, which piece 1 made, instead of a second sum.
- `OpaInput` and `OpaResult` are `DomainModel`s, frozen like the rest; only `OpaResult` lets extra keys pass.
- The four checks have private names. The tests use small rules of their own, so a change of `rules.yaml` breaks none of them, and have names that say the rule.
- One test more: the end of one text and the start of the next make no term.

## Phase 3: Policy documentation

**Status:** done

**Files:** `docs/policy.md`, `tests/policy/test_docs.py`

**Built:** the four rules in words, a real question and answer of Open Policy Agent, and the same rules in Rego.

**Verify:** `python -m pytest tests/policy/test_docs.py -v`: 3 passed

**Deviations:**
- The headings are fewer than the plan's: one for moving to Open Policy Agent holds the question, the answer and the Rego.
- Instead of looking for words, the test reads the two JSON examples with `OpaInput` and `OpaResult`, and asks for every key of the rules file.
- The Rego was evaluated with OPA 1.23 on this page's question, and gave this page's answer. OPA isn't part of the tests.

## Review fixes

A code review of the whole piece found two faults in `src/studio/policy/text.py`. Both are mended on the feature branch, with tests in `tests/policy/test_text.py`:
- Dropping every combining mark also dropped the Japanese voicing marks, so ゴア (gore) was found in コア (core). Only accents, Arabic and Hebrew points and invisible characters are dropped now.
- Terms in Korean, Thai, Lao, Burmese and Khmer weren't found inside a sentence, because these scripts attach words or endings to each other. They are treated like Chinese and Japanese now.
