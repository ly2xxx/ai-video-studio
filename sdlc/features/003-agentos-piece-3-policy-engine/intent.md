<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-3@181f5a6 -->
# Intent: Policy engine

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
The studio’s owner and operators need to know before a run renders or spends whether a script crosses a scene-count, render-cost, auto-approval or content limit. Without one readable policy, those decisions are hard to inspect, hard to change safely, and can let an expensive or unsuitable run proceed.

## Outcome
A run can be judged against a versioned policy file that can be read and replaced without changing the workflow. The judgment returns a policy decision that lists every rule violation, and the policy rules, text matching, engine protocol, OPA-compatible request/response shapes and documentation are available in `src/studio/policy` and exported from `studio.policy` for later stages to use.

## Done when
- The policy package supplies the approved `rules.yaml` with its four limits and disallowed terms, and `load_rules` refuses unknown keys, an empty normalized term and an auto-approve budget above the maximum.
- Text matching normalizes case, accents, invisible and full-width characters, line breaks and punctuation; it finds whole terms in Latin and Chinese/Japanese text, treats a term literally rather than as a pattern, and leaves `Gregore` and `gorey` alone.
- `YamlPolicyEngine` applies all four checks in order, returns all violations together, allows each limit at its boundary, formats amounts with `:f`, checks title, logline, characters and scenes but not quoted evidence, and denies an auto-approve run above budget instead of sending it to a person.
- `DEFAULT_RULES`, `OpaInput`, `OpaResult`, `PolicyEngine`, `PolicyRules`, `YamlPolicyEngine` and `load_rules` are exported from `studio.policy`; the OPA result ignores extra server keys, refuses `{}`, and accepts the approved OPA response fixture.
- `docs/policy.md` documents the four rules, both JSON shapes and the same rules in Rego marked as not used in v1; the new policy tests cover text, rules, the YAML engine and OPA fixtures.
- The existing tests still pass.

## Not in scope
- Running an OPA sidecar or depending on a live OPA server in v1; the Rego is reference documentation only.
- Wiring policy decisions into the graph, worker, API, UI or approval flow; this piece provides the engine and contract only.
- Additional policy rules, per-user policies or a policy-editing UI beyond the four named rules.
- Changes to the domain models, `RunStore`, migrations or workflow code.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/design.md#done`
- `docs/phase-1.md#piece-3`

