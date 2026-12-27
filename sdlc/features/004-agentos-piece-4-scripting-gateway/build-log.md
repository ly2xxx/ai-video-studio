# Build log: 004-agentos-piece-4-scripting-gateway

## Phase 1: Catalog, errors, requests and draft conversion

**Status:** done

**Files:** `src/studio/gateways/__init__.py`, `src/studio/gateways/errors.py`, `src/studio/gateways/catalog.py`, `src/studio/gateways/catalog.yaml`, `src/studio/gateways/scripting.py`, `tests/builders.py`, `tests/gateways/__init__.py`, `tests/gateways/test_builders.py`, `tests/gateways/test_catalog.py`, `tests/gateways/test_scripting.py`

**Built:** the models that people can choose, in a file that is checked when it is read; what is asked of a writer and what comes back; and a draft that turns into a script with our version and our words of the evidence.

**Verify:** `python -m pytest tests/gateways/test_builders.py tests/gateways/test_catalog.py tests/gateways/test_scripting.py -v`: 19 passed

**Deviations:**
- Spec 17 can't happen: piece 1's `SceneSpec` refuses a scene that cites nothing. A test shows that a draft with such a scene is refused.
- The three tests of the builders are one, which proves the same. `make_scene` can cite any evidence by itself, so `make_scene_citing` isn't needed.
- The builders use the defaults that `tests/builders.py` already has (`RUN_ID`, `make_script`), not new ones.

## Phase 2: Prompts and deterministic mock gateway

**Status:** done

**Files:** `pyproject.toml`, `uv.lock`, `src/studio/gateways/prompts.py`, `src/studio/gateways/mock_scripting.py`, `tests/gateways/test_prompts.py`, `tests/gateways/test_mock_scripting.py`

**Built:** the messages for a model, in which a file's text can't pass for an instruction, and a writer without a model whose script is the same every time.

**Verify:** `python -m pytest tests/gateways/test_prompts.py tests/gateways/test_mock_scripting.py -v`: 10 passed

**Deviations:**
- `MockScriptingGateway()` takes no profile: it would only keep it. The design names none, and the usage says `mock`.
- The evidence is in the narration, which the viewer hears, and the brief is in the prompt. The plan put the evidence into the prompt.
- A revision is part of the one user message instead of a second one.
- A few tests are joined. Every assertion of the plan is covered.

## Phase 3: OpenAI-compatible gateway and factory

**Status:** done

**Files:** `src/studio/gateways/openai_client.py`, `src/studio/gateways/openai_scripting.py`, `src/studio/gateways/factory.py`, `tests/gateways/provider.py`, `tests/gateways/test_openai_client.py`, `tests/gateways/test_openai_scripting.py`, `tests/gateways/test_factory.py`

**Built:** one client for a provider's own address and for a LiteLLM proxy. An invalid answer goes back once. Tokens and cost are added up over both calls, and are told also when the second one fails.

**Verify:** `python -m pytest tests/gateways/test_factory.py tests/gateways/test_openai_client.py tests/gateways/test_openai_scripting.py -v`: 25 passed. `python -m pytest -q`: 366 passed, 49 skipped

**Deviations:**
- An address that is no API (a base URL without its `/v1`, say) answers 200 with a web page, which the library hands on as text. That is `ModelRefused` with a hint; the plan had nothing for it. `expect` in `openai_client.py` checks it.
- Problems are told by `describe` alone, also for an answer that isn't JSON and for unknown evidence, so the plan's own sentences for these aren't needed.
- `asking` tells 429 and 5xx apart by the library's exceptions instead of the number.

## Review fixes

The whole change was reviewed before phase 3 was merged. Two findings, both fixed, each with a test:
- `factory.py`: a key that ends in a newline, as one from a Kubernetes Secret often does, was sent as it was and reported as "can't be reached". It is stripped, and nothing but spaces counts as missing.
- `catalog.py`: an error about the catalog repeated what the file says, also a key that somebody wrote there by mistake. It tells only the place now.
