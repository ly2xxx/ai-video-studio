# Pictures from the image model

The studio can write a script and render clips, but nothing in it draws a picture. LiteLLM's proxy answers
`gemini/gemini-nano-banana-3` with a JPEG in a second or two, so a person can type what they want to see, get the
picture, and see the ones they made before — a first step towards a picture book that a film could be made from. It is
built in 3 pieces, one SDLC feature each, in order, each on the code the earlier ones merged: extend those files, never
redesign them.

## Rules for every piece

- **The catalog** (`src/studio/gateways/catalog.py`, `catalog.yaml`): a new top-level key `image:` joins `scripting:`,
  `embedding:` and `video:`. Every profile has `kind`, `id`, `label`, `size`; one reached over HTTP adds `base_url`,
  `model`, `api_key_env`. Ids match `^[a-z0-9-]{1,30}$`. Extend `_find`, `_choices`, `_ids_differ`; add no parallel
  mechanism.
- **The gateways** (`src/studio/gateways/`): one file per kind, made in `factory.py` from a profile and `environ`. Only
  `find_key` reads a model's key. HTTP models go through `make_client` and `asking` / `expect` (`openai_client.py`), so
  their errors are the studio's `ModelError`s.
- **The API** (`src/studio/api/`): routes in `_studio_routes` (`app.py`), answers in `views.py`, refusals as
  `Refusal(status, code, message, field)`, with the codes that exist: `unknown_model` 422, `not_found` 404,
  `invalid_request` 422, `storage_unavailable` 503.
- **The contracts are regenerated in the same piece**: `python -m studio.api.contract` writes `contracts/openapi.json`,
  then `npm run types` writes `frontend/src/api/schema.ts`. CI fails on a diff in either.
- **Storage**: bytes go into the artifact store under a key that `keys.py` makes. A signed link (`presign_get`) is how a
  browser sees a picture: an `<img>` can't send the studio's token.
- **Tests**: pytest runs offline — no network, no real key, no MinIO; the frontend's are vitest with `fakeStudio`. Copy
  the style of `tests/gateways/test_openai_scripting.py`, `tests/api/test_runs.py`, `frontend/tests/start.test.tsx`.
- **Never in scope**: a picture as input for a script or a run, a picture book, a budget or policy decision for
  pictures, deleting or editing one, more than one size in the screen, tracing an image call, a second queue, a new
  dependency, and any change to the video path or to `studio-video`.
- Every text a person reads uses the straight apostrophe `'`.

## Facts the plan must not guess

Read from the code and the running proxy on 2026-12-29. Use these exactly.

- `catalog.py`: `ModelCatalog` has `scripting`, `embedding`, `video`; `ModelChoices` has `scripting`, `video`;
  `choices()` returns `ModelChoices`. `_find(profiles, id)` raises `UnknownProfile`, which `errors.py` answers with 422
  `unknown_model`.
- `catalog.yaml` is `DEFAULT_CATALOG`; `STUDIO_MODEL_CATALOG` may name another. A key is never written there, only
  `api_key_env`.
- `factory.py`: `find_key(profile, environ) -> SecretStr` raises `MissingKey`; `make_client(base_url, key) -> OpenAI`
  (120 s, `max_retries=2`).
- `openai_client.py`: `asking(name)` turns the library's errors into `ModelTooSlow`, `ModelUnavailable` or
  `ModelRefused`; `expect(kind, answer, name)` refuses an answer of the wrong kind. `Text` (`src/studio/domain/base.py`)
  refuses a blank string and NUL, so a blank `prompt` is a 422 with field `prompt`.
- The proxy, verified with `curl` against the running container: `POST /v1/images/generations` with
  `{"model": "gemini/gemini-nano-banana-3", "prompt": "…", "n": 1, "size": "1024x1024"}` answers 200 with
  `{"created", "data": [{"b64_json", "url", "revised_prompt"}], "usage"}`. The bytes are a JPEG (`FF D8 FF E0`),
  1024×1024, about 1 MB; `revised_prompt` was `""`. The model is registered with `mode: image_generation`.
- `src/studio/artifacts/base.py`: `ArtifactStore.put(key, data, content_type)`, `presign_get(key, expires_seconds, *,
  save_as=None)`; `memory.py` answers `https://memory.invalid/<key>?expires=<n>`; `keys.py` makes every key.
- `src/studio/api/errors.py`: `RecordNotFound` is 404 `not_found`, `ArtifactStoreUnavailable` 503
  `storage_unavailable`. `app.py`: `_studio_routes` begins with `store, service, catalog = …`; `LINK_LASTS =
  timedelta(hours=1)`; `show_film` builds links with `container.artifacts.presign_get`.
- `src/studio/container.py`: `Container` is a frozen dataclass built once in `open_container`; `sessions =
  make_session_factory(engine)`; `scripting(profile_id)` is a closure over `catalog` and `environ`.
- `src/studio/store/run_store.py`: `RunStore(sessions)` writes with `with self._sessions.begin() as session`; the body
  is JSON. Rows are in `src/studio/store/tables.py`.
- `tests/store/test_migrations.py` (Postgres) requires the migrated schema to equal `Base.metadata`, so a new table
  needs a migration (`migrations/versions/`, copy `0003_run_spans.py`) *and* a row class.
- `tests/api/conftest.py`: the `desk` fixture gives `.client`, `.start()`, `.dispatcher`, `.container`.
  `tests/gateways/provider.py`: `Provider(*answers)` takes an `httpx2.Response`; `.client(base_url)` is an `OpenAI` over
  it, `.asked` the requests, `.sent(i)` their JSON body.
- `frontend/src/api/client.ts`: `request(method, path, {json, form})` prefixes `/api` and sends the token;
  `queries.ts`: `read<T>(path, signal)`. `app.tsx` lists the routes; `tests/fake-studio.ts` holds `MODELS` and
  `fakeStudio(answers)`, keyed `"GET /pictures"`.

## Done

Nothing yet.

## Piece 1: The image model and a gateway that draws

A person's prompt becomes a picture: from the default catalog, through LiteLLM's proxy, with an offline profile that
needs no key.

- `litellm.yaml`: a fourth entry, `model_name: studio-image`, `model: gemini/gemini-nano-banana-3`, `api_key:
  os.environ/GEMINI_API_KEY`, `model_info.mode: image_generation`; a comment says each picture is paid for.
- `catalog.yaml`: a top-level `image:` — `{id: mock, kind: mock, label: "Offline demo (drawn here)", size: 512x512}`
  and `{id: litellm, kind: openai, label: "LiteLLM proxy", base_url: http://litellm:4000/v1, model: studio-image,
  api_key_env: LITELLM_API_KEY, size: 1024x1024}`.
- `catalog.py`: `Size = Annotated[str, Field(pattern=r"^[1-9][0-9]*x[1-9][0-9]*$")]`; `MockImage(DomainModel)` with
  `kind: Literal["mock"]`, `id`, `label`, `size: Size`; `OpenAIImage(OpenAIProfile)` adding `size: Size`; `ImageProfile`
  the discriminated union; `ModelCatalog.image` (min length 1, `_ids_differ`), `image_profile(id)`, `ModelChoices.image`.
- `image.py`: `ImageRequest(DomainModel)` with `prompt: Text`; `ImageReply(DomainModel)` with `data: bytes`,
  `media_type: Text`, `model: Text`, `revised_prompt: Text | None = None`; `ImageGateway(Protocol)` with `draw(request)
  -> ImageReply`; `media_type_of(data) -> str | None` knows JPEG, PNG and WebP by their first bytes, else `None`.
- `mock_image.py`: `MockImageGateway(profile)` draws a PNG of the profile's size with `zlib` and `struct` only — one flat
  colour from `sha256(prompt)`, the same bytes for the same prompt.
- `openai_image.py`: `OpenAIImageGateway(client, profile)`; `draw` calls `client.images.generate(model=…, prompt=…, n=1,
  size=profile.size)` inside `asking`, decodes `data[0].b64_json` (a base64 error is a `ModelRefused`), refuses a reply
  with no `b64_json` or bytes that `media_type_of` doesn't know, and keeps `revised_prompt` when not blank.
- `factory.py`: `make_image_gateway(profile, environ)` — mock, else `OpenAIImageGateway(make_client(...), profile)`.
- `ModelChoices` gains a required `image`: add one to `MODELS` in `frontend/tests/fake-studio.ts`, then regenerate
  `contracts/openapi.json` and `frontend/src/api/schema.ts`.
- Tests: `tests/gateways/test_image.py` (`media_type_of` for the three and for text; the mock's PNG header, its size
  from IHDR, the same prompt twice) and `tests/gateways/test_openai_image.py` (the path, the body's `model`, `prompt`,
  `n`, `size`; a JPEG reply; an empty `data`; a 400; a 429), plus `tests/gateways/test_catalog.py` extended for both
  profiles and for `choices().image` holding only `id` and `label`.

## Piece 2: Pictures kept and served

Everything a picture needs to come back after a reload: a row, the bytes in the store, and two routes.

- `src/studio/domain/picture.py`: `Picture(DomainModel)` with `id: Text`, `prompt: Text`, `profile: Text`, `model: Text`,
  `media_type: Text`, `size_bytes: Annotated[int, Field(ge=0)]`, `revised_prompt: Text | None = None`, `created_at:
  UtcTime`; exported from `src/studio/domain/__init__.py`.
- `src/studio/store/tables.py`: `PictureRow(Base)` — `__tablename__ = "pictures"`, `id` primary key, `created_at:
  Mapped[datetime]`, `body: Mapped[Body]`. `migrations/versions/0004_pictures.py`, after `0003`, makes exactly that.
- `src/studio/artifacts/keys.py`: `picture_key(picture_id) -> str` returning `pictures/<id>`.
- `src/studio/store/picture_store.py`: `PictureStore(sessions)` with `save(picture)`, `get(picture_id)` (raising
  `RecordNotFound` from `run_store.py`, whose 404 already exists) and `recent(limit)`, newest first.
- `src/studio/pictures.py`: `PictureService(pictures, artifacts, gateway, clock=utc_now)` where `gateway` is
  `Callable[[str], ImageGateway]`; `draw(prompt, profile_id) -> Picture` asks the gateway, puts the bytes at
  `picture_key` with the reply's media type, and saves; `recent(limit)` reads the store.
- `src/studio/container.py`: `PictureStore(sessions)` and an `image(profile_id)` closure beside `scripting`; `Container`
  gains `pictures: PictureStore` and `images: PictureService`.
- `src/studio/api/views.py`: `DrawPicture(DomainModel)` with `prompt: Text` and `profile: Text` (the body a person
  sends); `PictureView(DomainModel)` with `picture: Picture` and `url: Text`; `PicturePage(DomainModel)` with
  `pictures: tuple[PictureView, ...]`.
- `src/studio/api/app.py`: `POST /api/pictures` (JSON `DrawPicture`, 201, `PictureView`) and `GET /api/pictures`
  (`limit` 1–100, default 24, `PicturePage`). A view's `url` is `container.artifacts.presign_get(picture_key(...),
  int(LINK_LASTS.total_seconds()))`.
- Regenerate `contracts/openapi.json` and `frontend/src/api/schema.ts`.
- Tests: `tests/api/test_pictures.py` — a picture from the `mock` profile (201, the `prompt` echoed, `media_type` is
  `image/png`, `url` names `pictures/<id>`), it comes back first in `GET /api/pictures`, `limit` is honoured and refused
  out of range, an unknown profile is 422 `unknown_model`, a blank prompt is 422 `invalid_request`. Copy
  `tests/api/test_runs.py`.

## Piece 3: The Pictures screen

A page where a person types what they want to see, presses one button, and sees the picture with the earlier ones.

- `frontend/src/api/queries.ts`: `usePictures()` reads `GET /pictures` (`limit=24`, no polling); `useDrawPicture()` sends
  `{prompt, profile}` to `POST /pictures` and then invalidates `["pictures"]`.
- `frontend/src/pages/pictures.tsx`: `PicturesPage` — an `<h1>`, a form with a labelled `<textarea name="prompt">`, a
  `<select>` of `useModels().data?.image` named `profile`, and a "Draw it" button disabled while a draw is pending or the
  models aren't read; a hint that the provider charges for each picture. Below, the gallery: an `<ol>` of `<li>` with
  `<img src={url} alt={prompt}>` at 512 px wide at most, the prompt, and a "Save it" link (`<a href={url} download>`). An
  empty gallery says "No pictures yet." A refusal shows `Problem`.
- `frontend/src/app.tsx`: the route `{ path: "/pictures", element: <PicturesPage /> }`.
- `frontend/src/parts/shell.tsx`: a `<nav>` in the masthead with a `Link` to `/pictures` reading "Pictures".
- `frontend/src/styles.css`: `.pictures` rules beside `.start`, and `.picture-wall` as a grid whose images keep their
  square shape.
- Tests: `frontend/tests/pictures.test.tsx` — the empty gallery; typing and pressing send `{prompt, profile}` to
  `POST /pictures` and the answer appears as an `img` with that `src` and `alt`; a 422 shows its message; the page passes
  `expectNoAccessFault()`. Add `PICTURES` and `makePicture()` to `frontend/tests/fake-studio.ts`. Copy
  `frontend/tests/start.test.tsx`.
