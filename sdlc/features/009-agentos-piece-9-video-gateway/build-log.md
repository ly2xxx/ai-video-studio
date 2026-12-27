# Build log: 009-agentos-piece-9-video-gateway

## Phase 1: Lengths, failure and catalog

**Status:** done

**Files:** `src/studio/domain/{__init__,policy,render}.py`, `src/studio/gateways/catalog.{py,yaml}`, `contracts/`, `docs/policy.md`, `tests/domain/{test_policy,test_render}.py`, `tests/fixtures/opa/input.json`, `tests/gateways/test_catalog.py`, `tests/api/test_runs.py`

**Built:** a model that makes clips of 4, 6 or 8 seconds is paid for those lengths, and policy reckons with them. A job says why it needs a person. The catalog offers the offline model, LiteLLM and a provider of one's own.

**Verify:** `python -m pytest tests/domain/test_policy.py tests/domain/test_render.py tests/gateways/test_catalog.py tests/api/test_runs.py tests/api/test_contract.py tests/policy/test_docs.py tests/policy/test_opa.py -v`: 81 passed

**Deviations:**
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
- An offline clip is as long and as large as it was asked for, and its picture comes from the key. The plan's clip is always one black second of 32 by 32, so a film of them would show nothing.
- The offline model remembers in its job's id what it needs, as planned; the id also holds the length and the size.
- The tests have other names than the plan's; each behaviour of the plan has one.
