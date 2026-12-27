<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-4@0b6ef29 -->
# Intent: Scripting Gateway (AgentOS piece 4)

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
The studio's film-production flow and its operators need a script written from a brief and cited evidence using a text model. Without one provider-neutral gateway, every caller would repeat key handling, error mapping, token and cost accounting, prompt safety and repair behavior, so spend is opaque and the risk of leaking credentials or treating untrusted evidence as instructions grows.

## Outcome
`studio.gateways` is the studio's single door to text models. It defines typed model errors that carry any usage already paid; a YAML model catalog with one or more uniquely identified scripting profiles for a mock, a direct OpenAI-compatible endpoint and a LiteLLM proxy; and a `ScriptingGateway` protocol whose request carries the run, brief, evidence, version and optional prior script and feedback, and whose reply carries a `FilmScript` plus `ModelUsage`. The catalog exposes only id/label choices, rejects duplicate or invalid profile ids, and refuses unknown profiles and missing or empty keys.

A model's answer is accepted only as a validated draft, then converted to a script with the request's version and only the evidence its scenes cite, in the request's order. Prompting treats evidence as escaped, delimited quoted data, includes the draft schema, supports a revision with the script so far and feedback, and turns validation problems into a readable description for one repair. The mock gateway deterministically writes three four-second scenes from the request and applies revision feedback to the named scene or the first. The OpenAI-compatible gateway works the same way against a direct provider or a LiteLLM proxy, requests JSON, repairs one invalid answer, accumulates tokens and cost over both calls and failed corrections, maps provider failures to the named model errors with the specified messages and without keys or prompts. The shared test builders gain valid draft and script-request objects, and gateway tests use a provider mock rather than live network.

## Done when
- The catalog loads the `mock`, `direct`, and `litellm` profiles from YAML, rejects duplicate or invalid profile ids, presents only id/label choices, and refuses unknown profiles or missing/empty provider keys.
- A valid `ScriptRequest` produces a `ScriptReply` with a `FilmScript` and `ModelUsage`; a draft is accepted only after Pydantic validation, takes the request's version, and keeps only cited evidence in the request's order.
- Prompt construction escapes all evidence id/source/text, marks the evidence as quoted material rather than instructions, includes the draft schema, and turns validation errors into the specified readable problems for one repair.
- A direct provider address and a LiteLLM proxy are asked the same way through the OpenAI-compatible gateway; it requests JSON, repairs at most one invalid answer (no JSON, a missing field, or unknown evidence), totals tokens and cost to the last decimal over both calls and failed corrections, adds nothing when the server counts no tokens, and maps failures to `ModelUnavailable`, `ModelRefused`, or `ScriptRejected` with the specified messages and no key or prompt.
- The mock gateway writes the same three four-second scenes from the request every time and applies revision feedback to the named scene or the first.
- The existing tests still pass.

## Not in scope
Other model gateways (image, video, embeddings), RAG ingestion or retrieval, policy evaluation, graph/worker/API/UI integration, production secret provisioning, and live provider calls in tests. The approved v1 exclusions—OPA sidecar, Temporal cluster, MCP server, Terraform-managed RDS or ElastiCache, and user accounts—also remain out of scope.

## Open questions
- The catalog prices are marked as examples to check. Assumption: this piece ships those examples as placeholders, and operators replace them before relying on cost estimates.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/design.md#done`
- `docs/phase-1.md#piece-4`

