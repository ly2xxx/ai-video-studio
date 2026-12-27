# Build log: 009-agentos-piece-9-video-gateway

## Phase 1: Lengths, failure and catalog

**Status:** done

**Files:** `src/studio/domain/{__init__,policy,render}.py`, `src/studio/gateways/catalog.{py,yaml}`, `contracts/`, `docs/policy.md`, `tests/domain/{test_policy,test_render}.py`, `tests/fixtures/opa/input.json`, `tests/gateways/test_catalog.py`, `tests/api/test_runs.py`

**Built:** a model that makes clips of 4, 6 or 8 seconds is paid for those lengths, and policy reckons with them. A job says why it needs a person. The catalog knows three kinds of video model, and its file names the offline one and LiteLLM.

**Verify:** `python -m pytest tests/domain/test_policy.py tests/domain/test_render.py tests/gateways/test_catalog.py tests/api/test_runs.py tests/api/test_contract.py tests/policy/test_docs.py tests/policy/test_opa.py -v`: 81 passed

**Deviations:**
- `catalog.yaml` has no `direct` entry, as the design says: the example's dialect belongs to no real vendor, so a profile of it could never work. The plan took it that one was there already.
- The lengths are checked by the field's type (`Field(ge=1)`), where the plan has a validator of its own. The same values are refused.
- The example in `docs/policy.md` keeps the offline model, which makes every length, so its cost stays easy to follow. The Rego has the rule for fixed lengths.
- The tests have shorter names than the plan's; each behaviour of the plan has one.

## Phase 2: Gateway models, mock adapter and FFmpeg

**Status:** done

**Files:** `pyproject.toml`, `uv.lock`, `src/studio/ffmpeg.py`, `src/studio/gateways/{video,video_errors,clip_makers,mock_video}.py`, `tests/builders.py`, `tests/gateways/{test_video_errors,test_mock_video}.py`, `tests/test_ffmpeg.py`

**Built:** what every video provider can do: take a request under a key, say how far it is, and hand over the clip. The offline model does it without a network, makes the same clip for the same key, and can be busy, lose its answer or refuse a scene when the prompt says so. FFmpeg runs without a shell and never outlives its work.

**Verify:** `python -m pytest tests/gateways/test_video_errors.py tests/gateways/test_mock_video.py tests/test_ffmpeg.py -v`: 31 passed

**Deviations:**
- `Ffmpeg.run` and the clip makers are `async`, as the design says, where the plan has a blocking `Popen`. A worker makes several scenes at once in one event loop, and a cancelled scene has to stop its FFmpeg.
- When its work is cancelled, FFmpeg is killed and the cancel goes on (`CancelledError`), where the spec asks for `FfmpegFailed`. A cancel that turns into another error would be taken for a failed render.
- A job that will be blocked is not billed, because that is what providers do.
- An offline clip is as long and as large as it was asked for, and its picture comes from the key. The plan's clip is always one black second of 32 by 32, so a film of them would show nothing.
- The offline model remembers in its job's id what it needs, as planned; the id also holds the length and the size.
- The tests have other names than the plan's; each behaviour of the plan has one.

## Phase 3: HTTP adapters and factory

**Status:** done

**Files:** `src/studio/gateways/{http_video,litellm_video,direct_video,factory}.py`, `tests/gateways/{test_http_video,test_factory}.py`

**Built:** one adapter speaks to LiteLLM's proxy and one to a provider of one's own, through the same HTTP code: a request goes out once under its key, a refusal is told by its code and never in the provider's words, and a clip arrives whole or not at all. The key goes to the provider's own address and nowhere else.

**Verify:** `python -m pytest tests/gateways/test_http_video.py tests/gateways/test_factory.py -v`: 42 passed

**Deviations:**
- The clip makers in the factory's signature are the protocol `ClipMaker`, where the plan lists the two classes.
- An answer that is no job says "did not answer with a job", and a damaged body "sent an answer that can't be read", as the design has it. The spec has only the second.
- The example dialect has fields of its own (`jobs`, `duration`, `width`, `height`, `video_url`), so that the tests show two vendors that differ.
- Messages begin with the profile's name, as those of the script models do ("litellm can't be reached").
- The tests have other names than the plan's; each behaviour of the plan has one.

## Review fixes

The code review ran on a build of this piece before the pipeline did. It found nine faults, and all are mended in what the phases brought:

- LiteLLM calls a running job of Google's `processing`, which was refused, so a scene would have been paid up to five times.
- A stopped FFmpeg left half a clip; a mock job that failed once failed for ever.
- Damaged answers came through as raw library errors, and an empty job id crashed.
- A clip that had moved to another address was given up, and `null` fields made an answer unreadable.
- "Observer" counted as "server", and a clip held back by Google's filter looked like a server that is down.

The pipeline's own review found two more: a job that failed between the last question and the fetch lost its reason, and a vendor that repeats the key in its code could have had it shown. Both are mended.
