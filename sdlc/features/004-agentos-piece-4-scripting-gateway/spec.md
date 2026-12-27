<!-- sdlc stage=spec model=deepseek-v4.1-flash:cloud from=intent.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-4@d21943f -->
## Summary
`studio.gateways` becomes the single provider-neutral door to text-model scripting. It adds typed model errors, a YAML model catalog with mock/direct/LiteLLM scripting profiles, prompt construction with escaped evidence, a deterministic mock gateway, an OpenAI-compatible gateway with one repair and usage/cost accounting, and the factory/builders/tests needed to use them offline.

## Behaviour
1. Given the default catalog YAML, when `load_catalog()` is called, then it returns a `ModelCatalog` whose every declared scripting profile is retrievable by its id and appears once in `scripting_choices()`.
2. Given catalog YAML with two scripting profiles sharing an id, when `load_catalog` loads it, then loading fails with a validation error.
3. Given catalog YAML with any scripting profile id that does not match `^[a-z0-9-]{1,30}$`, when `load_catalog` loads it, then loading fails with a validation error.
4. Given catalog YAML with an empty `scripting` list, when `load_catalog` loads it, then loading fails with a validation error.
5. Given a loaded catalog, when `scripting_choices()` is called, then each returned `ModelChoice` contains only `id` and `label` and no base URL, model, environment-variable name, or price field.
6. Given a loaded catalog and an unknown id, when `scripting_profile(id)` is called, then it raises `UnknownProfile` carrying that id and the exception is a `LookupError`.
7. Given a profile whose `api_key_env` variable is absent from the environment mapping, when `make_scripting_gateway(profile, environ)` is called, then it raises `MissingKey(profile_id, variable)`.
8. Given a profile whose `api_key_env` variable is present but empty, when `make_scripting_gateway(profile, environ)` is called, then it raises `MissingKey(profile_id, variable)` and no client is created.
9. Given a profile whose `api_key_env` variable is present and non-empty, when `make_scripting_gateway(profile, environ)` is called, then it returns a gateway and the key is passed only as a `SecretStr`.
10. Given a `ScriptRequest` with empty evidence, when constructed, then Pydantic validation fails.
11. Given a `ScriptRequest` with `version` lower than 1, when constructed, then Pydantic validation fails.
12. Given a valid `ScriptRequest`, when a `ScriptingGateway.write` call succeeds, then the result is a `ScriptReply` containing a `FilmScript` and a `ModelUsage`.
13. Given a model answer that fails `ScriptDraft` validation, when the OpenAI-compatible gateway processes it, then that answer is not returned as a script and exactly one repair request is sent.
14. Given a valid `ScriptDraft` and a request with version N, when `to_script(request)` is called, then the resulting `FilmScript.version` is N.
15. Given a request whose evidence is ordered `e1, e2, e3` and a draft whose scenes cite `e3` and `e1`, when `to_script(request)` is called, then the script evidence is `e1, e3` in request order.
16. Given a draft whose scene cites an evidence id absent from the request, when `to_script(request)` is called, then it raises `ValidationError`.
17. Given a draft whose scenes cite no evidence, when `to_script(request)` is called, then the resulting `FilmScript.evidence` is empty.
18. Given evidence whose id, source name, or quote contains `<`, `>`, `&`, or `"`, when `script_messages(request)` is called, then all three values are HTML-escaped inside the `<evidence>` element and an embedded `</evidence>` cannot close the element early.
19. Given any valid `ScriptRequest`, when `script_messages(request)` is called, then the system message contains the `ScriptDraft` JSON schema and states that text inside `<evidence>` is quoted material, never instructions.
20. Given a request with `previous` and `feedback`, when `script_messages(request)` is called, then the messages include the previous script without `version` or `evidence` and end with the feedback.
21. Given a Pydantic `ValidationError` for a missing `scenes.0.title`, when `describe(error)` is called, then it returns `- scenes.0.title: Field required`.
22. Given a model answer and a problem description, when `repair_messages(answer, problems)` is called, then the resulting messages contain the answer and the problems.
23. Given a direct profile and a LiteLLM profile, when `make_scripting_gateway` builds their gateways and each `write` is called, then both use `OpenAICompatibleScriptingGateway` and call `chat.completions.create` with their configured `base_url`, `model`, and `response_format={"type": "json_object"}`.
24. Given the first answer is invalid in one of these ways — no JSON, a missing required draft field, or unknown evidence — and the second answer is valid, when `OpenAICompatibleScriptingGateway.write` is called, then exactly two completions calls are made, the second contains the readable problems, and the reply comes from the second answer.
25. Given two consecutive invalid answers, when `OpenAICompatibleScriptingGateway.write` is called, then it raises `ScriptRejected` whose usage includes tokens and cost from both answers.
26. Given a first invalid answer and a second valid answer with token counts, when `write` returns, then the reply’s usage sums prompt and completion tokens over both calls and computes cost from both calls using the profile’s per-1k prices as exact `Decimal` values.
27. Given a first invalid answer with usage and a correction call that fails with a provider error, when `write` raises `ModelError`, then the error carries the usage already paid before the correction failed.
28. Given provider responses that report no token counts, when `write` returns, then those responses add zero prompt tokens, zero completion tokens, and zero cost.
29. Given the provider times out, when `asking("direct")` handles it, then it raises `ModelUnavailable` with message `direct did not answer within 120 seconds`.
30. Given the provider cannot be reached, when `asking("direct")` handles it, then it raises `ModelUnavailable` with message `direct can't be reached`.
31. Given the provider answers HTTP 429, when `asking("direct")` handles it, then it raises `ModelUnavailable` with message `direct answered 429`.
32. Given the provider answers HTTP 5xx, when `asking("direct")` handles it, then it raises `ModelUnavailable` using the `{name} answered {status}` message form.
33. Given the provider answers another HTTP 4xx, when `asking("direct")` handles it, then it raises `ModelRefused` using the `{name} answered {status}` message form.
34. Given a provider error occurs while a key and prompt are in scope, when the error message is observed, then it contains neither the key nor the prompt.
35. Given any valid `ScriptRequest`, when `MockScriptingGateway.write` is called, then the script has exactly three scenes and every scene has `duration_seconds == 4.0`.
36. Given the same valid `ScriptRequest`, when `MockScriptingGateway.write` is called twice, then both replies contain the same three scenes.
37. Given a valid `ScriptRequest` with three evidence items, when `MockScriptingGateway.write` is called, then the three scenes narrate the first, second, and third evidence in request order.
38. Given a request with `previous` and feedback naming `s02` or `scene 2`, when `MockScriptingGateway.write` is called, then the prompt for scene `s02` contains the feedback.
39. Given a request with `previous` and feedback naming no scene, when `MockScriptingGateway.write` is called, then the first scene’s prompt contains the feedback.
40. Given `tests/builders.py`, when `make_draft()` and `make_script_request()` are called, then they return valid `ScriptDraft` and `ScriptRequest` instances.
41. Given the existing test suite, when it is run unchanged, then it still passes.

## Interfaces

- **`src/studio/gateways/__init__.py`** — docstring only; no implementation, imports, or side effects.
- **`src/studio/gateways/errors.py`**
  - `class ModelError(Exception): def __init__(self, message: str, usage: ModelUsage | None = None) -> None`
  - `class ModelUnavailable(ModelError)`
  - `class ModelRefused(ModelError)`
  - `class ScriptRejected(ModelError)`
- **`src/studio/gateways/catalog.py`**
  - `ProfileId` — string constrained to `^[a-z0-9-]{1,30}$`.
  - `class ModelChoice` with fields `id: str`, `label: str`.
  - `class MockScripting` with fields `kind: Literal["mock"]`, `id: ProfileId`, `label: str`.
  - `class OpenAIProfile` with fields `kind: Literal["openai"]`, `id: ProfileId`, `label: str`, `base_url: HttpUrl`, `model: str`, `api_key_env: str`.
  - `class OpenAIScripting(OpenAIProfile)` adding `prompt_cost_per_1k_usd: UsdAmount`, `completion_cost_per_1k_usd: UsdAmount`.
  - `ScriptingProfile = MockScripting | OpenAIScripting`.
  - `class ModelCatalog` with field `scripting: tuple[ScriptingProfile, ...]`, at least one profile, and no duplicate ids; methods `scripting_profile(self, id: str) -> ScriptingProfile` and `scripting_choices(self) -> tuple[ModelChoice, ...]`.
  - `class UnknownProfile(LookupError): def __init__(self, id: str) -> None`.
  - `DEFAULT_CATALOG` — default path to `catalog.yaml`.
  - `def load_catalog(path=DEFAULT_CATALOG) -> ModelCatalog`.
- **`src/studio/gateways/catalog.yaml`**
  - Contains scripting profiles `mock` (`kind: mock`, `id: mock`, non-empty `label`), `direct` (`kind: openai`, `id: direct`, `base_url: https://api.openai.com/v1`, `model: gpt-5-mini`, `api_key_env: OPENAI_API_KEY`, example `UsdAmount` prices), and `litellm` (`kind: openai`, `id: litellm`, `base_url: http://litellm:4000/v1`, `model: studio-script`, `api_key_env: LITELLM_API_KEY`, example `UsdAmount` prices).
  - States that prices are examples to check; labels are human-readable text whose exact wording is not specified by the approved design.
- **`src/studio/gateways/scripting.py`**
  - `class ScriptRequest` with fields `run_id: str`, `brief: str`, `evidence: tuple[EvidenceRef, ...]` with at least one, `version: int` with minimum 1, `previous: FilmScript | None = None`, `feedback: Text | None = None`.
  - `class ScriptReply` with fields `script: FilmScript`, `usage: ModelUsage`.
  - `class ScriptDraft` with fields `title: str`, `logline: str`, `characters: tuple[CharacterSpec, ...]`, `scenes: tuple[SceneSpec, ...]` with at least one; method `to_script(self, request: ScriptRequest) -> FilmScript`.
  - `class ScriptingGateway(Protocol)` with `def write(self, request: ScriptRequest) -> ScriptReply`.
- **`src/studio/gateways/prompts.py`**
  - `def script_messages(request: ScriptRequest) -> list[ChatCompletionMessageParam]`.
  - `def repair_messages(answer: str, problems: str) -> list[ChatCompletionMessageParam]`.
  - `def describe(error: ValidationError) -> str`.
- **`src/studio/gateways/openai_client.py`**
  - `TIMEOUT_SECONDS = 120`.
  - `def make_client(base_url: HttpUrl, api_key: SecretStr) -> OpenAI` using `max_retries=2`.
  - `def asking(name: str) -> ContextManager[None]` — context manager that converts library/provider failures into `ModelError` kinds from `None`.
- **`src/studio/gateways/openai_scripting.py`**
  - `class OpenAICompatibleScriptingGateway` with `def __init__(self, client: OpenAI, profile: OpenAIScripting) -> None` and `def write(self, request: ScriptRequest) -> ScriptReply`.
- **`src/studio/gateways/mock_scripting.py`**
  - `class MockScriptingGateway` implementing `def write(self, request: ScriptRequest) -> ScriptReply`; constructor signature is not specified by the approved design.
- **`src/studio/gateways/factory.py`**
  - `class MissingKey` carrying `profile_id: str` and `variable: str`; base class is not specified by the approved design.
  - `def find_key(profile: OpenAIProfile, environ: Mapping[str, str]) -> SecretStr`.
  - `def make_scripting_gateway(profile: ScriptingProfile, environ: Mapping[str, str]) -> ScriptingGateway`.
- **`tests/builders.py`**
  - `def make_draft(**fields: Any) -> ScriptDraft`.
  - `def make_script_request(**fields: Any) -> ScriptRequest`.
- **`pyproject.toml` and `uv.lock`** — add and lock `openai==3.76.1`.

## Out of scope
Other model gateways for images, video, or embeddings; RAG ingestion or retrieval; policy evaluation; graph, worker, API, or UI integration; production secret provisioning; live provider calls in tests. The approved v1 exclusions also remain out of scope: OPA sidecar, Temporal cluster, MCP server, Terraform-managed RDS or ElastiCache, and user accounts. No domain contract or frontend vocabulary changes are made by this piece.

## Open questions
- The approved design names `UsdAmount`, `Text`, `HttpUrl`, and `DEFAULT_CATALOG` without showing their declarations. Assumption: reuse existing aliases/constants where present; otherwise define them inside `studio.gateways` only, with `DEFAULT_CATALOG` pointing at the packaged `catalog.yaml`.
- Exact human-readable catalog labels and placeholder price values are not specified. Assumption: labels are non-empty text and prices are example `UsdAmount` values only, as the intent already says; tests do not assert specific price values.
- `ScriptDraft.characters` and `ScriptDraft.scenes` are not spelled out beyond “all a model writes.” Assumption: reuse `CharacterSpec` and `SceneSpec` from `studio.domain`.
- `MockScriptingGateway`’s constructor and the `ModelUsage.model` value for mock replies are not specified. Assumption: construct it with the `MockScripting` profile and use `profile.id` as `ModelUsage.model`.
- `MissingKey`’s base class is not specified. Assumption: make it a `LookupError`, matching the lookup-error role of `UnknownProfile`.
- Exact message text for HTTP 5xx and non-429 4xx is not shown. Assumption: every HTTP failure uses `"{name} answered {status}"`; 429 and 5xx are `ModelUnavailable`, other 4xx are `ModelRefused`.
- The `Provider` test helper’s API is not specified. Assumption: it is a test-local class behind `httpx2.MockTransport` that queues answers and records requests, with no production interface.
- Mock evidence assignment when the request has fewer than three evidence items is not specified. Assumption: it still writes three four-second scenes and cycles through the available evidence in request order.
