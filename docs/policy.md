# Policy

Before a script may cost money, the workflow asks a `PolicyEngine` one question and gets one decision. In v1 the engine is Python and reads
[`rules.yaml`](../src/studio/policy/rules.yaml); `load_rules(path)` reads another file.

| Rule | In the file | A script is denied when |
| :-- | :-- | :-- |
| `max_scenes` | `max_scenes: 12` | it has more scenes than this |
| `max_render_cost` | `max_render_cost_usd: 25` | its seconds × the model's price come to more than this; a scene is paid as the next longer clip that the model makes |
| `auto_approve_budget` | `auto_approve_budget_usd: 5` | the run skips the approval and costs more than this; it isn't sent to a person |
| `disallowed_term` | `disallowed_terms` | the title, the logline, a character or a scene has one of these terms as whole words; quoted evidence isn't checked |

Every rule is asked, and the decision lists all the problems. It is saved with the file's `version`, so an old decision can still be explained.

## Moving to Open Policy Agent

Not used in v1. The question and the answer already have the shape of OPA's REST API, so an engine that posts `OpaInput` to a sidecar and reads
`OpaResult` can take the place of `YamlPolicyEngine` without a change to the workflow.

The question is the body of `POST /v1/data/studio/policy/decision`:

```json
{
  "input": {
    "run_id": "0123456789abcdef0123456789abcdef",
    "script": {
      "version": 1,
      "title": "The Slow Road",
      "logline": "A snail crosses a road.",
      "characters": [
        {
          "id": "snail",
          "name": "Sam",
          "description": "A snail with an orange shell."
        }
      ],
      "scenes": [
        {
          "id": "s01",
          "title": "The road",
          "prompt": "A snail crosses a road at dawn.",
          "narration": "Sam sets off early.",
          "duration_seconds": 8,
          "character_ids": [
            "snail"
          ],
          "evidence_ids": [
            "e1"
          ]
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
      "cost_per_second_usd": "0.05",
      "clip_seconds": []
    },
    "auto_approve_script": false
  }
}
```

The answer:

```json
{
  "result": {
    "allow": true,
    "estimated_render_cost_usd": 0.4,
    "policy_version": "1",
    "violations": []
  }
}
```

Money is sent as text, so that no digit is lost; the policy turns it into a number. A server without the policy answers `{}`. `OpaResult` refuses
that: no answer is not a yes.

The same rules in Rego, with `rules.yaml` loaded as `data.rules` (`opa run --server policy.rego rules:rules.yaml`):

```rego
package studio.policy

import rego.v1

# A scene is paid as the shortest clip that is long enough, or else the longest that the model makes.
long_enough(wanted) := {length | some length in input.video_model.clip_seconds; length >= wanted}

paid(wanted) := wanted if count(input.video_model.clip_seconds) == 0

paid(wanted) := min(long_enough(wanted)) if count(long_enough(wanted)) > 0

paid(wanted) := max(input.video_model.clip_seconds) if {
	count(input.video_model.clip_seconds) > 0
	count(long_enough(wanted)) == 0
}

cost := sum([paid(scene.duration_seconds) | some scene in input.script.scenes]) * to_number(input.video_model.cost_per_second_usd)

violations contains {"rule": "max_scenes", "message": sprintf("%d scenes; the most is %d", [count(input.script.scenes), data.rules.max_scenes])} if {
	count(input.script.scenes) > data.rules.max_scenes
}

violations contains {"rule": "max_render_cost", "message": sprintf("rendering costs about $%v; the most is $%v", [cost, data.rules.max_render_cost_usd])} if {
	cost > data.rules.max_render_cost_usd
}

violations contains {"rule": "auto_approve_budget", "message": sprintf("rendering costs about $%v; without an approval the most is $%v", [cost, data.rules.auto_approve_budget_usd])} if {
	input.auto_approve_script
	cost > data.rules.auto_approve_budget_usd
}

texts contains {"where": "the title", "text": input.script.title}

texts contains {"where": "the logline", "text": input.script.logline}

texts contains {"where": sprintf("character %s", [c.id]), "text": concat("\n", [c.name, c.description])} if some c in input.script.characters

texts contains {"where": sprintf("scene %s", [s.id]), "text": concat("\n", [s.title, s.prompt, s.narration])} if some s in input.script.scenes

# Case and spaces only: accents, and terms inside a Chinese, Japanese, Korean or Thai sentence, are missed here.
# A sidecar should be sent text that Python has made plain.
plain(text) := trim_space(regex.replace(lower(text), `[^\pL\pN]+`, " "))

violations contains {"rule": "disallowed_term", "message": sprintf("%s has the term '%s'", [found.where, term])} if {
	some found in texts
	some term in data.rules.disallowed_terms
	contains(concat("", [" ", plain(found.text), " "]), concat("", [" ", plain(term), " "]))
}

decision := {
	"allow": count(violations) == 0,
	"violations": violations,
	"policy_version": data.rules.version,
	"estimated_render_cost_usd": cost,
}
```
