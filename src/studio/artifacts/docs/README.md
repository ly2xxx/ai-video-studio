# The artifacts

Everything the studio keeps that is not a row in Postgres lives here: the files a person uploads, one clip for every
paid render, the joined film, and its captions. The folder is a protocol with two implementations behind it, and one
module that decides what a key is allowed to say.

Open [how a file moves through the artifact store](artifacts-data-flow.html) for the picture. It is a standalone page,
made from this repository at `1adc93e`, and it works without a network connection.

## The protocol

[`base.py`](../base.py) declares `ArtifactStore` (lines 18-53) and the two errors it may raise. A caller never learns
which store it talks to.

| Method | Line | What it promises |
| :-- | :-- | :-- |
| `put(key, data, content_type)` | [base.py#L19-L21](../base.py#L19-L21) | Replaces what is there. For small things: a source file, the captions. |
| `put_file(key, path, content_type)` | [base.py#L23-L25](../base.py#L23-L25) | The same, for a file that should not be read into memory: a clip, the film. |
| `get(key)` | [base.py#L27-L29](../base.py#L27-L29) | The bytes, or `ArtifactNotFound`. |
| `download_to(key, path)` | [base.py#L31-L33](../base.py#L31-L33) | The bytes into a file, and no half of a file at `path` when it fails. |
| `exists(key)` | [base.py#L35](../base.py#L35) | Whether it is there, without the bytes. |
| `list_keys(prefix)` | [base.py#L37-L39](../base.py#L37-L39) | The keys under a prefix, in alphabetical order. |
| `delete(keys)` | [base.py#L41-L43](../base.py#L41-L43) | A key that is not there is no error, so a clean-up can run twice. |
| `presign_get(key, expires_seconds, save_as=None)` | [base.py#L45-L49](../base.py#L45-L49) | An address a browser can fetch for a while. It is **not** checked whether the file is there. |
| `check()` | [base.py#L51-L53](../base.py#L51-L53) | Raises `ArtifactStoreUnavailable` when files cannot be stored. `/readyz` asks it. |

The two errors are the whole failure vocabulary: `ArtifactNotFound` for a key that is not there
([base.py#L8-L11](../base.py#L8-L11)), and `ArtifactStoreUnavailable` for a store that did not answer or refused
([base.py#L14-L15](../base.py#L14-L15)).

## The keys

[`keys.py`](../keys.py) line 1 states the rule: it is the only place where keys are made, **so that no name from outside
can leave its run's folder**. Nothing else in the studio concatenates a key.

| Function | Key it makes | Line |
| :-- | :-- | :-- |
| `sources_prefix(run_id)` | `runs/<run id>/sources/` | [L8-L9](../keys.py#L8-L9) |
| `source_key(run_id, name)` | `runs/<run id>/sources/<percent-encoded name>` | [L12-L19](../keys.py#L12-L19) |
| `clip_key(run_id, idempotency_key)` | `runs/<run id>/clips/<idempotency key>.mp4` | [L22-L24](../keys.py#L22-L24) |
| `film_key(run_id, script_version)` | `runs/<run id>/film/<version>.mp4` | [L27-L28](../keys.py#L27-L28) |
| `captions_key(run_id, script_version)` | `runs/<run id>/film/<version>.vtt` | [L31-L32](../keys.py#L31-L32) |
| `temporary_prefix(run_id)` | `tmp/<run id>/`, for scratch that need not last | [L35-L37](../keys.py#L35-L37) |
| `source_name(key)` | the percent-decoded last part of a source key | [L40-L41](../keys.py#L40-L41) |

Why `source_key` is written the way it is ([L12-L19](../keys.py#L12-L19)): `quote(name, safe="")` puts the whole name
into one part of the key, so `a/notes.md` and `b/notes.md` stay apart and `../x` goes nowhere; an empty name, one over
800 bytes once encoded, the names `.` and `..`, and a name with a NUL are refused. `clip_key` uses the job's idempotency
key, so a render that runs twice finds the same file. `film_key` and `captions_key` carry the script version, so a
revised script writes beside the old film instead of over it. `temporary_prefix` is exported from
[`__init__.py`](../__init__.py#L11) but nothing calls it today.

## Which store

[`factory.py`](../factory.py) picks one, once, when the container is built ([container.py#L69](../../container.py#L69)):

- **No `STUDIO_S3_BUCKET`** — `InMemoryArtifactStore`, with a warning at [L21](../factory.py#L21): the files live in that
  process and are gone when it ends. That is the setting to run one process, tests and a first look.
- **A bucket** — `S3ArtifactStore` with up to three clients ([L27-L29](../factory.py#L27-L29)): one for uploading and
  reading, one that knows the address a browser reaches (`STUDIO_S3_PUBLIC_ENDPOINT_URL`), and an impatient one used
  only to ask whether the bucket is there.

[`make_s3_client`](../s3.py#L22-L37) fixes the timeouts, the retries and the addressing style, and says why patience is
a per-client choice: "a patient client moves films, one that isn't answers a probe, which must not hold a thread for
minutes" ([L23](../s3.py#L23)). The settings say the rest: no bucket means memory ([settings.py#L90-L91](../../settings.py#L90-L91)),
a public address is "used for nothing but links" ([L95-L96](../../settings.py#L95-L96)), and with a queue you need
Postgres and a bucket ([L99-L104](../../settings.py#L99-L104)).

[`ensure_bucket.py`](../ensure_bucket.py) makes the bucket for a local run — `python -m studio.artifacts.ensure_bucket`,
checking first and tolerating two runs at once ([L12-L20](../ensure_bucket.py#L12-L20)) — while on AWS Terraform makes
it instead ([L1](../ensure_bucket.py#L1)).

## What writes, and what reads

| Step | What it calls | Where |
| :-- | :-- | :-- |
| A person starts a run | `put(key, data, "application/octet-stream")` for each uploaded file, after `source_key` | [service.py#L80-L83](../../graph/service.py#L80-L83) |
| That run could not be saved | `delete(keys)`, but only once the database says there is no such run | [service.py#L91-L102](../../graph/service.py#L91-L102), the decision at [L94-L100](../../graph/service.py#L94-L100) |
| A step reads the brief's files | `list_keys(sources_prefix(...))`, then `get(key)` and `source_name(key)` | [nodes.py#L83-L84](../../graph/nodes.py#L83-L84) |
| A scene is rendered | `clip_key(run_id, idempotency_key)`, fetch into a temporary file, `put_file(key, clip, "video/mp4")` | [render_service.py#L223-L228](../../worker/render_service.py#L223-L228) |
| The film is assembled | `download_to` each clip, join, `put_file(film_key, ..., "video/mp4")`, `put(captions_key, ..., "text/vtt")` | [assembler.py#L18-L30](../../film/assembler.py#L18-L30) |
| The page asks for the film | `presign_get` twice, one hour, the second with `save_as` | [app.py#L118-L122](../../api/app.py#L118-L122), the hour at [L21](../../api/app.py#L21) |
| The page asks for the captions | `get(captions_key(...))`, answered inline as `text/vtt` | [app.py#L124-L128](../../api/app.py#L124-L128) |
| A run is cancelled | a compensation per paid object, then `delete(task.object_keys)` | [service.py#L158-L163](../../graph/service.py#L158-L163), [compensation.py#L21-L30](../../worker/compensation.py#L21-L30) |
| `/readyz` asks | `artifacts.check` | [container.py#L100](../../container.py#L100), [s3.py#L100-L102](../s3.py#L100-L102) |

A clip is written with the key that its idempotency key implies, so the file and the paid request are the same fact
written twice: delete the row and the clip is unreachable, keep both and a retry finds it.

## What the store says when it can't

The S3 store turns the library's exceptions into the studio's two, in one place ([s3.py#L104-L115](../s3.py#L104-L115)):

- `NoSuchKey`, or a bare `404` when the bucket itself is there, becomes `ArtifactNotFound`. The extra question exists
  because S3 answers the same bare 404 for a missing file and a missing bucket ([L117-L123](../s3.py#L117-L123)).
- Everything else becomes `ArtifactStoreUnavailable`, and only the error's **code** is kept, because the library's
  message quotes key ids ([L106](../s3.py#L106)).
- `delete` still reads `Errors` out of a 200 answer, because S3 kept some keys while saying it was fine
  ([L84-L91](../s3.py#L84-L91)).
- `exists` is `head_object` with `ArtifactNotFound` swallowed ([L71-L77](../s3.py#L71-L77)).

Those two errors travel out of the folder unchanged: `ArtifactStoreUnavailable` is answered as `503 storage_unavailable`
([errors.py#L56](../../api/errors.py#L56), [L85-L88](../../api/errors.py#L85-L88)), and `ArtifactNotFound` is one of the
errors that stops a run ([runner.py#L27](../../graph/runner.py#L27)).

## Rules that hold everywhere

- **One module makes keys.** A caller passes a run's id and a name, never a path.
- **A link is not a file.** `presign_get` signs an address without asking whether the object is there
  ([base.py#L46-L48](../base.py#L46-L48)), so a page can hold a link to something that was since deleted.
- **Deleting can run twice.** `delete` forgives a missing key ([base.py#L42](../base.py#L42)), and the compensator
  returns early when the task is already done ([compensation.py#L26-L27](../../worker/compensation.py#L26-L27)), under
  the run's lock, because a step of that run may be writing the very files that have to go ([L24](../../worker/compensation.py#L24)).
- **No half files.** S3 downloads under another name ([s3.py#L69](../s3.py#L69)); the in-memory store writes `.part` and
  renames ([memory.py#L26-L32](../memory.py#L26-L32)).
- **The in-memory store keeps the same promises**, with an address that goes nowhere
  ([memory.py#L45-L47](../memory.py#L45-L47)) and a `check` that always answers ([L49-L50](../memory.py#L49-L50)) — which
  is what lets the tests run offline.

## The files

| File | What it is |
| :-- | :-- |
| `base.py` | The protocol, the two errors, and what each method promises. |
| `keys.py` | The only place a key is made, and the one place a name from outside is cleaned. |
| `factory.py` | Which store the settings ask for, and the three S3 clients. |
| `s3.py` | S3 or MinIO: put, get, list, delete, presign, and the library's errors turned into the studio's. |
| `memory.py` | Files in a dictionary, for tests and a first look. |
| `ensure_bucket.py` | Makes the bucket for a local run; Terraform does it on AWS. |
| `__init__.py` | What the rest of the studio imports: the protocol, the errors, the keys. |
