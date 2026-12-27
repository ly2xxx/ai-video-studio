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
