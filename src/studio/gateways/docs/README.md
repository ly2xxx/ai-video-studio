# The gateways

Everything in the studio that talks to a model goes through this folder, and nothing else in the studio does. A caller
deals in the studio's own objects — a `ScriptRequest` and a `ScriptReply`, a `VideoRequest` and a `ProviderJob`, a list
of texts and the numbers that stand for them. Turning those into an HTTP call, and a provider's answer back into them,
is the gateways' whole job.

Open [how data moves through the gateways](gateways-data-flow.html) for the picture. It is a standalone page, made from
this repository at `9a46be9`, and it works without a network connection.

## The five steps

1. **Ask.** A caller hands in a profile id. The graph's drafting step passes the run's `script_model`; the render worker
   passes the run's stored `VideoModelConfig`; the evidence index passes the one embedding profile the studio was
   started with.
2. **Resolve.** `ModelCatalog` (in [catalog.py](../catalog.py)) turns the id into a profile: its kind, the model's name,
   the address, the name of the environment variable that holds the key, and the prices. An id that is not in the file
   raises `UnknownProfile`.
3. **Build.** [factory.py](../factory.py) picks the adapter by kind, and for a profile that is reached over HTTP it
   reads the secret with `find_key`. A variable that is missing or blank raises `MissingKey`, which names the variable
   and not the key.
4. **Speak.** The adapter translates. Scripting and embeddings use the OpenAI client; video submits, polls and downloads
   through its dialect. Whatever comes back is parsed into a studio object, or refused.
5. **Reach.** LiteLLM's proxy is one address for every vendor, and the profiles shipped here use it; the proxy's own
   file (`deploy/helm/ai-video-studio/files/litellm.yaml`) says which model a name like `studio-script` really reaches.
   The other keyed scripting profile, `direct`, is there as an example of a provider's own address. A profile of kind
   `direct` for video would skip the proxy and speak to a vendor's own API instead.

## A profile, and the four adapters

`catalog.yaml` has three sections — `scripting`, `embedding`, `video` — and every entry in them is one profile. A profile
that needs a key never holds it: `api_key_env` names the variable.

| Kind | What it means | Adapter |
| :-- | :-- | :-- |
| `mock` (scripting, embedding, video) | Nothing leaves this process. | `MockScriptingGateway`, `HashEmbedding`, `MockVideoAdapter` |
| `openai` (scripting, embedding) | Any address that speaks OpenAI's API, a provider's own or a proxy. | `OpenAICompatibleScriptingGateway`, `OpenAICompatibleEmbedding` |
| `litellm` (video) | The proxy's video routes, which front every vendor the same way. | `LiteLLMVideoAdapter` with `LiteLLMDialect` |
| `direct` (video) | A vendor's own address, in the dialect its entry names. | `DirectVideoAdapter` with a `VideoDialect` |

Two details are worth knowing before changing anything here.

- A video run keeps the model it was approved with. `video_profile_of(chosen)` returns the profile from today's catalog
  with `model` replaced by the one the run recorded, so editing the catalog never re-prices or re-routes a run that has
  already been approved. [rendering.py](../../worker/rendering.py) caches the gateway per `VideoModelConfig`.
- The mock video adapter bills like a real one: a key it has already charged for is not charged twice. Three words in a
  scene's prompt make it fail on purpose — `[busy]`, `[lost]`, `[blocked]` — so the studio's handling of a refusal, a
  lost answer and a late failure can be seen without spending anything.

## What comes back

- **Scripting** answers `ScriptReply`: a `FilmScript` and a `ModelUsage`. The usage's cost is the token counts times the
  profile's `prompt_cost_per_1k_usd` and `completion_cost_per_1k_usd`. A model that counts nothing costs nothing in the
  record, which is why the price of a profile has to be right.
- **Video** answers `ProviderJob` — an id and `running`, `succeeded` or `failed`, with a `RenderFailure` whose
  `RenderErrorKind` says what went wrong. The clip itself is a second call, `fetch`, which writes to a path and leaves no
  half of a file behind when it fails.
- **Embeddings** answer one vector per text. They are refused unless there is exactly one per text, each with the
  profile's `dimensions` numbers, and none of them all zeros — a zero vector has no direction, so nothing can be near it.

## What can go wrong

The library's own errors quote keys, prompts and addresses, so they never leave this folder. `asking` in
[openai_client.py](../openai_client.py) turns them into the studio's words, and `expect` refuses an answer of the wrong
kind — an address that is not an API answers 200 with a web page, and the client hands that on as a plain string.

| Raised | When | Who catches it |
| :-- | :-- | :-- |
| `ModelTooSlow` | No answer in 120 seconds. It may have been written and billed. | `STOPS_THE_RUN` in [runner.py](../../graph/runner.py) |
| `ModelUnavailable` | Can't be reached, 429, or 5xx. | `STOPS_THE_RUN` |
| `ModelRefused` | A 4xx, or an answer the client could not read. | `STOPS_THE_RUN` |
| `ScriptRejected` | Two answers in a row that were not a valid script. Both were paid for. | `STOPS_THE_RUN` |
| `MissingKey` | The profile's variable is empty. | `STOPS_THE_RUN`, through `ModelError` |
| `VideoGatewayError` | A video call failed; `answer_lost` says it may have reached the provider. | The render worker, which retries under the same key |

## Rules that hold everywhere

- **One place reads a key.** `find_key` is called only from the three makers in `factory.py`.
- **A second try is the caller's decision, except in the client.** The OpenAI client asks twice more by itself after a
  timeout, a 429 or a 5xx. The video adapter never tries again — a clip is paid for, so the worker retries under the same
  idempotency key and writes down what it did.
- **Nothing shows a secret.** A vendor's sentence that repeats the key has it replaced with `[key]` before the message is
  stored or shown.
- **A provider's redirect is followed by hand**, and only an address at the provider's own origin is given the key; any
  other hop must be https.
- **Tests run offline.** The mock profiles and the `Provider` in `tests/gateways/provider.py` keep every test in this
  folder off the network.

## Adding a model, or a vendor

- **A model behind the proxy**: add it to `litellm.yaml` with the `model_name` the catalog already asks for, or add a
  profile to `catalog.yaml` that names it.
- **A vendor's own API**: write a `VideoDialect` — its submit path, its body, its job path, and how to read a job — and
  name it in a `kind: direct` profile's `dialect`. The transport, the redirects, the timeouts and the redaction are
  already in [http_video.py](../http_video.py).
- **A new kind of model**: a new profile class in `catalog.py` with its own literal `kind`, a protocol beside the
  existing ones (`scripting.py`, `video.py`), an adapter, and one more `isinstance` branch in `factory.py`. Nothing
  outside this folder has to learn about it.

## The files

| File | What it is |
| :-- | :-- |
| `catalog.py`, `catalog.yaml` | The profiles, and what the browser may choose. |
| `factory.py` | From a profile to an adapter, and the only reader of a key. |
| `scripting.py` | `ScriptRequest`, `ScriptReply`, `ScriptDraft`, and the gateway protocol. |
| `video.py` | `VideoRequest`, `ProviderJob`, `VideoGatewayError`, and the gateway protocol. |
| `openai_client.py` | The client, the 120-second timeout, and `asking` / `expect`. |
| `openai_scripting.py` | Chat completions, a JSON answer, one repair, and the cost. |
| `http_video.py` | Everything video providers share: submit, poll, download, redirects, redaction. |
| `litellm_video.py`, `direct_video.py` | Two dialects: the proxy's, and a vendor's own. |
| `mock_scripting.py`, `mock_video.py` | The offline profiles, and the failures a demo can ask for. |
| `prompts.py` | The messages a scripting model is sent, and the repair. |
| `errors.py`, `video_errors.py` | What can go wrong, in words that are safe to show. |
| `clip_makers.py` | The ffmpeg clip the offline video model writes. |
