<!-- sdlc stage=plan model=deepseek-v4.1-flash:cloud from=intent.md,spec.md,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-3.md#look-and-feel,docs/phase-3.md#piece-13@0b566d5 -->
## Approach
Add `save_as` to the artifact stores and `FilmLinks.download_url`, then build the checked-in generated TypeScript client and the three screens in four reviewable slices over the existing typed API, using a fake studio for offline Vitest tests and no new backend behaviour beyond the download name.

## Coverage

| Done when (intent.md) | Spec behaviours | Phase |
| :-- | :-- | :-- |
| `/` starts a run from a brief, files or a folder, shows what was accepted and what was refused and why, both models, what skipping script approval means, and the films that exist; it creates a run. | 1–6, 36–38, 39–42 | Phase 2 |
| `/runs/:id` shows the next step as the main message, the strip of scenes sized by length with their seconds, one row per scene with state, attempt and next try, a player with captions that begins at the chosen scene, newest-first history, and step durations; cancelling asks first and says what is kept; a stuck scene takes a new prompt or model; a finished film downloads as `film-<run_id>.mp4`. | 7–17, 32–38, 39–42 | Phase 3 |
| `/runs/:id/script` shows what changed since another version in scenes, logline and characters, sources one click away, lets someone ask for changes, edit scenes by hand, approve, or reject with a reason, with the policy answer and estimate before the button; a decision is blocked while an older version is read or a scene's form is open, and unsent words survive a newer version, a failed save or someone else's decision. | 18–31, 36–42 | Phase 4 |
| The OpenAPI contract and generated TypeScript client are checked in; CI's `web` job runs lint, typecheck, tests and build and fails when the client is out of date. | 43 | Phase 1 |
| Every view has loading, empty, error and long states in words; the app is usable by keyboard at 360 px and at 200%, announces changes, has no state by colour alone, moves focus into dialogs and back, respects reduced motion, and axe reports no access fault on each screen. | 38–42 | Phases 2–4 |
| The existing tests still pass. | 44 | Phases 1–4 |

## Phase 1: The contract, the client and the rules
<!-- phase: 1 -->
<!-- targets: .github/workflows/ci.yml, .gitignore, contracts/openapi.json, contracts/package.json, package.json, package-lock.json, src/studio/api/app.py, src/studio/api/views.py, src/studio/artifacts/base.py, src/studio/artifacts/memory.py, src/studio/artifacts/s3.py, tests/api/test_film.py, tests/artifacts/test_store.py, tests/test_ci.py, frontend/.oxlintrc.json, frontend/package.json, frontend/tsconfig.json, frontend/vite.config.ts, frontend/src/api/client.ts, frontend/src/api/identity.ts, frontend/src/api/queries.ts, frontend/src/api/schema.ts, frontend/src/lib/conversation.ts, frontend/src/lib/diff.ts, frontend/src/lib/polling.ts, frontend/src/lib/scenes.ts, frontend/src/lib/sources.ts, frontend/src/lib/trace.ts, frontend/src/lib/words.ts, frontend/tests/setup.ts, frontend/tests/fake-studio.ts, frontend/tests/client.test.ts, frontend/tests/lib.test.ts -->
<!-- frozen: frontend/src/domain.test.ts, tests/conftest.py, tests/builders.py, tests/api/test_runs.py, tests/artifacts/conftest.py -->

**Goal:** A finished film’s presigned link names `film-<run_id>.mp4`, the generated client is checked in, and the `web` CI job fails if that client is stale.

**Changes:**
- `src/studio/artifacts/base.py`: change the protocol method to `def presign_get(self, key: str, expires_seconds: int, *, save_as: str | None = None) -> str`. With `save_as`, the link must carry `attachment; filename="<save_as>"`; without it, keep today’s result exactly.
- `src/studio/artifacts/memory.py`: implement `InMemoryArtifactStore.presign_get(self, key: str, expires_seconds: int, *, save_as: str | None = None) -> str`. Return the existing synthetic URL, and when `save_as` is not `None` append `?response-content-disposition=` plus `urllib.parse.quote(f'attachment; filename="{save_as}"', safe="")`. Do not serve bytes.
- `src/studio/artifacts/s3.py`: implement `S3ArtifactStore.presign_get(self, key: str, expires_seconds: int, *, save_as: str | None = None) -> str`. Keep the existing client/bucket call, and add `Params["ResponseContentDisposition"] = f'attachment; filename="{save_as}"'` only when `save_as` is not `None`.
- `src/studio/api/views.py`: keep `FilmLinks` as a `DomainModel` with `download_url: str`; no other field changes.
- `src/studio/api/app.py`: keep `def show_film(run_id: Text) -> FilmLinks`; return `FilmLinks(download_url=container.artifacts.presign_get(film_key(run_id), <existing expiry>, save_as=f"film-{run_id}.mp4"))`. Do not add routes.
- `contracts/package.json`: private npm workspace named `contracts`; dependencies exactly `openapi-typescript` `7.13.0`, `typescript` `5.9.3`; script `"types": "openapi-typescript openapi.json -o ../frontend/src/api/schema.ts"`.
- `package.json`: add `contracts` to `workspaces` beside `frontend`; add `"types": "npm run types --workspace contracts"`. Keep existing `scripts.test` and `scripts.typecheck` unchanged. Update `package-lock.json` for the new workspace and packages.
- `frontend/package.json`: add the exact pins from Piece 13: runtime `react`, `react-dom` `19.3.1`, `react-router-dom` `7.18.8`, `@tanstack/react-query` `5.108.11`, `@fontsource-variable/archivo` `6.0.1`; dev `vite` `8.4.6`, `@vitejs/plugin-react` `6.4.0`, `typescript` `7.1.2`, `vitest` `5.1.2`, `jsdom` `31.3.0`, `@testing-library/react` `16.3.3`, `@testing-library/user-event` `14.6.15`, `axe-core` `4.14.1`, `oxlint` `1.99.0`. Add scripts `lint` (`oxlint src tests`), `typecheck` (`tsc --noEmit`), `test` (`vitest run`), `build` (`tsc --noEmit && vite build`). Add `@types/react` and `@types/react-dom` if not already present, pinned for React 19.3.1, because `jsx: "react-jsx"` needs their declarations; see Open questions.
- `frontend/tsconfig.json`: strict TypeScript, `jsx: "react-jsx"`, `moduleResolution: "Bundler"`, `lib: ["ES2022","DOM","DOM.Iterable"]`, `types: ["vitest/globals","vite/client"]`, include `src`, `tests`, `vite.config.ts`, no emit.
- `frontend/vite.config.ts`: `defineConfig` from `vitest/config`, `plugins: [react()]`, `test: { environment: "jsdom", setupFiles: ["./tests/setup.ts"], globals: true, restoreMocks: true }`.
- `frontend/.oxlintrc.json`: browser/es2022 environment; no blanket ignores.
- `frontend/src/api/client.ts`: export `type Method = "GET"|"POST"|"PATCH"|"DELETE"`, `interface RequestOptions { body?: unknown; signal?: AbortSignal; headers?: Readonly<Record<string,string>> }`, `class ApiProblem extends Error` with `readonly status: number`, `readonly code: string`, `readonly field: string | null`, and `class Unreachable extends Error`. Export `async function request<T>(method: Method, path: string, options: RequestOptions = {}): Promise<T>`. It sends identity headers from `identityHeaders()`, JSON-encodes plain objects, leaves `FormData` untouched, returns `undefined as T` for 204, parses JSON for JSON responses and text otherwise, turns non-2xx into `ApiProblem` using `body.code` or `body.detail.code` and status, turns network failures into `Unreachable`, and calls `markTokenRejected()` on 401.
- `frontend/src/api/identity.ts`: key `studio.actor`, key `studio.token`, key `studio.tokenRejected` in `window.localStorage` only. Export `interface Identity { actor: string; token: string }`, `readIdentity(): Identity`, `saveIdentity(identity: Identity): void`, `forgetIdentity(): void`, `markTokenRejected(): void`, `useIdentity(): Identity`, `useTokenRejected(): boolean`, `identityHeaders(): Record<string,string>`, and `actorHeader(actor: string): string`. `actorHeader` is `encodeURIComponent(actor)`. Send the actor as `X-Studio-Actor`; send the token as `Authorization: Bearer <token>` unless the checked-in API facts show another header, see Open questions. `saveIdentity` clears the rejected flag and notifies `useSyncExternalStore` subscribers.
- `frontend/src/api/queries.ts`: import schema component types from `./schema`. Export `runIdOf(view: components["schemas"]["RunView"]): string` (the run’s id from the started view), `queryKeys`, `useModels(): UseQueryResult<components["schemas"]["ModelChoices"], Error>`, `useRuns(): UseQueryResult<components["schemas"]["RunPage"], Error>`, `useRun(id: string)`, `useScript(id: string, version: number)`, `useCaptions(id: string): UseQueryResult<string, Error>`, `useAudit(id: string)`, `useTrace(id: string)`, `useFilm(id: string)`, `useStartRun(): UseMutationResult<components["schemas"]["RunView"], Error, StartRunInput>`, `useReviewScript(id: string): UseMutationResult<void, Error, components["schemas"]["ReviewCommand"]>`, `useResumeScene(id: string, sceneId: string): UseMutationResult<void, Error, components["schemas"]["ResumeScene"]>`, and `useCancelRun(id: string): UseMutationResult<void, Error, void>`. Use `encodeURIComponent` on every id. `StartRunInput` is `{ brief: string; scriptProfile: string; videoProfile: string; files: File[] }`; append `brief`, `script_profile`, `video_profile`, and each file as `files`. `useRun` polls with `pollDelay` every 2 s while the status can change, and stops on final states, hidden tabs, a 401 `ApiProblem`, or an error; revalidate on `visibilitychange` back to visible.
- `frontend/src/api/schema.ts`: generated by `npm run types`; check it in.
- `frontend/src/lib/polling.ts`: export `FINAL_RUN_STATUSES` exactly `completed`, `stopped_without_render`, `cancelled`, `failed`; `isFinal(status)`, `canChange(status)`, and `pollDelay({ status, hidden, unauthorized, failed }): number | false`. Return `2000` only when the status exists, can change, the document is visible, no 401 is known, and there is no error; otherwise `false`.
- `frontend/src/lib/scenes.ts`: export `sceneWidths(seconds: readonly number[]): number[]` returning percentages that sum to 100, equal widths when all seconds are zero, and `secondsLabel(seconds: number): string`.
- `frontend/src/lib/diff.ts`: define the local types `TextScene { id: string; text: string }`, `ScriptText { scenes: readonly TextScene[]; logline: string; characters: readonly string[] }`, `Difference` (`same`, `changed`, `added`, `removed`), `ScriptDiff`, and `diffScript(left: ScriptText, right: ScriptText): ScriptDiff`. Compare scenes by `id`, and report logline and character additions, removals and changes.
- `frontend/src/lib/sources.ts`: export `SourceLink { label: string; href: string }`, `sourceHref(source: { download_url: string }): string`, and `sourceLinks(sources: readonly { name: string; download_url: string }[]): SourceLink[]`. This assumes the script response names a source download URL; see Open questions.
- `frontend/src/lib/trace.ts`: export `durationLabel(startedAt: string, endedAt: string | null, now?: Date): string` and `newestFirst<T extends { at: string }>(items: readonly T[]): T[]`.
- `frontend/src/lib/words.ts`: export `RUN_WORDS: Record<RunStatus,string>`, `JOB_WORDS: Record<JobStatus,string>`, `REVIEW_WORDS: Record<ReviewAction,string>`, and `plural(count: number, one: string, many: string): string`. Use plain words from the look-and-feel vocabulary; no state is named only by colour.
- `frontend/src/lib/conversation.ts`: export `HeldText { text: string; version: number; sceneId: string | null }`, `held(text: string, version: number, sceneId?: string | null): HeldText`, `keepOnNewVersion(current: HeldText, nextVersion: number): HeldText`, and `decisionBlock(input: { viewingVersion: number; latestVersion: number; sceneFormOpen: boolean; approvingWithWish: boolean }): string | null`. Return a sentence when the viewer is on an older version, a scene form is open, or approval is attempted while a change request is written.
- `.github/workflows/ci.yml`: add the `web` job: checkout, Node from `.nvmrc`, `npm ci`, `npm run lint --workspace frontend`, `npm run typecheck --workspace frontend`, `npm exec --workspace frontend -- vitest run`, `npm run build --workspace frontend`, then `npm run types` and `git diff --exit-code -- frontend/src/api/schema.ts`.
- `.gitignore`: ignore `node_modules/`, `frontend/dist/` and `contracts/node_modules/`; do not ignore `frontend/src/api/schema.ts`.
- `python -m studio.api.contract` writes `contracts/openapi.json`; regenerate after the backend change and check it in.

**Definition of done:**
- [ ] `tests/artifacts/test_store.py`, test `test_presign_get_names_the_download_only_when_asked`: proves spec 17’s naming rule. Use `InMemoryArtifactStore` and the existing `artifacts` S3 fixture. Put a key, call `presign_get(key, 60)`, assert the decoded URL contains neither `attachment` nor the save name; call `presign_get(key, 60, save_as="film-run-1.mp4")`, assert the decoded URL contains `attachment` and `film-run-1.mp4`. Tear down the moto/S3 fixture in its existing fixture finalizer; no server runs.
- [ ] `tests/api/test_film.py`, test `test_film_download_names_the_run`: proves spec 17 through HTTP. Seed a completed run and film artifact with the existing `desk`/`open_studio` helpers exactly as `tests/api/test_runs.py` does, call `GET /api/runs/{id}/film`, assert 200, unquote `download_url`, and assert it contains `attachment` and `film-<run_id>.mp4`. Use the existing context manager fixture so the test app closes.
- [ ] `tests/test_ci.py`, test `test_web_job_runs_the_gates_and_the_stale_client_check`: parse `.github/workflows/ci.yml` with `yaml.safe_load`; assert `jobs["web"]` exists and its `run` steps include `npm ci`, lint, typecheck, `vitest run`, build, and `npm run types` followed by `git diff --exit-code -- frontend/src/api/schema.ts`.
- [ ] `frontend/tests/client.test.ts`, test `sends the actor percent-encoded and the token`: save actor `Ada Lovelace`, token `t`; answer a request with the fake studio; assert `X-Studio-Actor` is `Ada%20Lovelace` and `Authorization` is `Bearer t`. Test `turns a refusal into ApiProblem` asserts `instanceof ApiProblem`, `status`, `code`, `field`; test `turns a network failure into Unreachable`; test `a 401 marks the token rejected` and a new `saveIdentity` clears it. Use `beforeEach(() => localStorage.clear())` and call `fake.restore()` in `afterEach`.
- [ ] `frontend/tests/lib.test.ts`, tests `scene widths follow lengths`, `seconds label uses words`, `poll stops at final hidden and unauthorized states`, `diff reports scenes logline and characters`, `held words survive a newer version`, and `decision waits on an older version or an open scene form`. Assert concrete outputs, e.g. `sceneWidths([10,30])` is `[25,75]`, `pollDelay({status:"completed",hidden:false,unauthorized:false,failed:false})` is `false`, and `keepOnNewVersion(held("keep me",1),2).text` is `"keep me"`.

**Verify:**
```bash
python -m pytest tests/artifacts/test_store.py tests/api/test_film.py tests/test_ci.py -v
npm exec --workspace frontend -- vitest run tests/client.test.ts tests/lib.test.ts
npm run typecheck --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 2: The frame and a new film
<!-- phase: 2 -->
<!-- targets: frontend/index.html, frontend/public/icon.svg, frontend/src/main.tsx, frontend/src/app.tsx, frontend/src/styles.css, frontend/src/pages/start.tsx, frontend/src/pages/not-found.tsx, frontend/src/parts/shell.tsx, frontend/src/parts/identity-dialog.tsx, frontend/src/parts/dialog.tsx, frontend/src/parts/problem.tsx, frontend/src/parts/run-list.tsx, frontend/src/parts/source-picker.tsx, frontend/tests/studio.tsx, frontend/tests/start.test.tsx -->
<!-- frozen: frontend/src/domain.test.ts, frontend/tests/client.test.ts, frontend/tests/lib.test.ts, frontend/tests/fake-studio.ts, tests/conftest.py, tests/builders.py -->

**Goal:** `/` shows both model choices, a brief, files or a folder, what skipping approval means, accepted and refused sources, and finished films, and a valid submission opens the new run page.

**Changes:**
- `frontend/index.html`: app shell with `<div id="root">`, title “Studio”, icon link to `/icon.svg`.
- `frontend/public/icon.svg`: simple static studio mark; no external asset.
- `frontend/src/main.tsx`: import `@fontsource-variable/archivo`, `./styles.css`, `React.StrictMode`, `QueryClientProvider`, `BrowserRouter`, and render `<App />` into `#root`. Create one `QueryClient` with `retry: false` for tests only via app-level defaults; do not add another store.
- `frontend/src/app.tsx`: export `function App(): React.JSX.Element`. Routes: `/` renders `StartPage`; `*` renders `NotFoundPage`. Phase 3 and 4 add the run and script routes here.
- `frontend/src/styles.css`: implement the look-and-feel tokens: table `#e6ecee`, sheet `#fff`, ink `#14303a`, pencil `#49616a`, line `#b9c7cc`, petrol `#0a6473`, petrol dark `#084c58`, tape yellow `#f5c52c`, done `#2b7449`, stop `#b3261e`; light only; left-aligned; Archivo variable; no capitalised labels, no monospaced labels, no shadowed-card rows. Add `@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation-duration: 0.01ms !important; transition-duration: 0.01ms !important; } }`.
- `frontend/src/parts/dialog.tsx`: export `function Dialog(props: { open: boolean; title: string; onClose(): void; children: React.ReactNode }): React.JSX.Element`. Use a native `<dialog>`; on open call `showModal()`, focus the first focusable control, on close call `close()` and restore focus to the previously focused element. Label the dialog with the title id.
- `frontend/src/parts/identity-dialog.tsx`: export `function IdentityDialog(): React.JSX.Element`. It opens when no token is stored or `useTokenRejected()` is true. Fields `Actor` and `API token`; button `Save identity`. `saveIdentity` stores both in `localStorage` only and closes. The token is never rendered in the page after saving.
- `frontend/src/parts/problem.tsx`: export `function Problem(props: { error: Error; onRetry?: () => void }): React.JSX.Element`. `ApiProblem` shows its message and, when `field` exists, the field; `Unreachable` shows “The studio could not be reached. Check the connection and try again.” Include a retry button only when `onRetry` is provided.
- `frontend/src/parts/shell.tsx`: export `function Shell(props: { children: React.ReactNode }): React.JSX.Element` with a header, the studio name, an identity button, `<main id="main">`, and `IdentityDialog`.
- `frontend/src/parts/source-picker.tsx`: export `function SourcePicker(props: { files: readonly File[]; folder: readonly File[]; onFiles(files: File[]): void; onFolder(files: File[]): void; disabled?: boolean }): React.JSX.Element`. Label `Files` is `<input type="file" multiple>`. Label `Folder` is `<input type="file" multiple webkitdirectory>` set with `useRef`/`setAttribute("webkitdirectory","")`; both keep all chosen files in memory and never treat names as paths.
- `frontend/src/parts/run-list.tsx`: export `function RunList(props: { page: components["schemas"]["RunPage"] | undefined }): React.JSX.Element`. Filter to runs whose status is `completed`, sort newest first by the run’s `id` or returned order, render each as a link to `/runs/<encoded id>`. Empty text: “No film has been finished yet.”
- `frontend/src/pages/not-found.tsx`: export `function NotFoundPage(): React.JSX.Element` with a link home and the words “That page does not exist.”
- `frontend/src/pages/start.tsx`: export `function StartPage(): React.JSX.Element`. Use `useModels`, `useRuns`, and `useStartRun`. Render `Shell`, `h1` “Make a film”, brief textarea labelled `Brief`, `SourcePicker`, checkbox labelled `Skip script approval` with the sentence “The studio will render the first script without waiting for your approval.”, two selects labelled `Scripting model` and `Video model`, accepted-source list, refusal alert, start button `Start run`, and `RunList`. On submit: if the brief is blank, do not call fetch and show the sentence “A brief is needed.”; if either model is missing, show “Choose a scripting model and a video model.”; otherwise call `useStartRun`, and on success navigate to `/runs/${runIdOf(view)}`. On `ApiProblem` from a start refusal, show its message and field as an alert, list the other chosen sources as accepted, and do not navigate. Loading text “Loading the studio…”; empty models text “The studio has no model choices yet.”; error text via `Problem`.
- `frontend/tests/studio.tsx`: export `function renderStudio(ui: React.ReactNode, options?: { route?: string }): RenderResult`, rendering inside `StrictMode`, `MemoryRouter`, and a fresh `QueryClient` with retry off and `gcTime: 0`. Export `async function expectNoAccessFault(container: HTMLElement): Promise<void>` using `axe.run(container)` and asserting `violations` is empty.
- `frontend/tests/start.test.tsx`: tests below. Use `installFakeStudio` and `renderStudio(<App />)`. In `afterEach`, call `fake.restore()`; `setup.ts` already cleans the DOM.

**Definition of done:**
- [ ] `frontend/tests/start.test.tsx`, test `shows both model choices and requires one of each`: proves spec 1. Fake `GET /api/models` with scripting and video choices; assert both labelled selects are present; submit without choosing and assert no POST and the choose-models sentence.
- [ ] `frontend/tests/start.test.tsx`, test `starts a run with brief profiles and an empty file list`: proves specs 2, 4 and 6. Type a brief, choose profiles, click `Start run`; read the captured `FormData` and assert `brief`, `script_profile`, `video_profile`, and zero `files`; assert navigation to `/runs/film-1` from the fake response. Render `RunList` with completed runs and assert newest-first links and the empty sentence in a second case.
- [ ] `frontend/tests/start.test.tsx`, test `refuses a blank brief locally`: proves spec 5. Assert no `POST /api/runs` and the alert “A brief is needed.”
- [ ] `frontend/tests/start.test.tsx`, test `shows a refused source and accepted sources`: proves spec 3. Upload `notes.txt` and `good.md`; fake `POST /api/runs` with status 422 and body `{ code: "source_refused", message: "notes.txt is not a supported document", field: "files" }`; assert the alert names `notes.txt`, `good.md` is listed as accepted, and no navigation happened.
- [ ] `frontend/tests/start.test.tsx`, test `says what skipping approval means`: proves spec 2. Assert the checkbox label and its sentence are present.
- [ ] `frontend/tests/start.test.tsx`, test `has no access fault`: call `expectNoAccessFault(document.body)` after the start page settles.
- [ ] Dialog focus and reduced motion are exercised: open the identity dialog, assert focus moves inside, close it, assert focus returns to the identity button; with `matchMedia("(prefers-reduced-motion: reduce)")` mocked true, open a dialog and assert no transition class is applied. This proves parts of specs 40 and 41 early.

**Verify:**
```bash
npm exec --workspace frontend -- vitest run tests/start.test.tsx
npm run typecheck --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 3: The film
<!-- phase: 3 -->
<!-- targets: frontend/src/app.tsx, frontend/src/pages/run.tsx, frontend/src/pages/film.tsx, frontend/src/parts/cut.tsx, frontend/src/parts/mark.tsx, frontend/src/parts/next-step.tsx, frontend/src/parts/player.tsx, frontend/src/parts/scene-row.tsx, frontend/src/parts/history.tsx, frontend/src/parts/trace.tsx, frontend/tests/film.test.tsx, frontend/tests/shell.test.tsx -->
<!-- frozen: frontend/src/domain.test.ts, frontend/tests/client.test.ts, frontend/tests/lib.test.ts, frontend/tests/fake-studio.ts, frontend/tests/studio.tsx, frontend/tests/start.test.tsx, tests/conftest.py, tests/builders.py -->

**Goal:** `/runs/:id` makes the next step the main message, shows the cut, scene rows, player with captions, newest-first history, step durations, cancel confirmation, resume controls, and the named film download, and polling obeys final, hidden and 401 stops.

**Changes:**
- `frontend/src/app.tsx`: add route `/runs/:id` rendering `RunPage`.
- `frontend/src/pages/run.tsx`: export `function RunPage(): React.JSX.Element`. Use `useParams`, `useRun`, `useAudit`, `useTrace`, and `useFilm` when the run is completed. Render loading “Loading run…” with the id in words, empty “This run has no scenes yet.” or “Nothing has happened yet.”, and `Problem` for errors. Main content: `NextStep`, `Cut`, selected scene player, one `SceneRow` per scene, `History`, `Trace`, cancel button, and `Film` download panel. Do not fix heights; the whole page scrolls.
- `frontend/src/parts/next-step.tsx`: export `function NextStep(props: { step: components["schemas"]["NextStep"] }): React.JSX.Element`. Render `step.headline` as the page `h1`, `step.detail` as body text, and the actions as plain buttons or links. This is the largest message on the page.
- `frontend/src/parts/mark.tsx`: export `function Mark(props: { state: RunStatus | JobStatus }): React.JSX.Element`. Render a pattern class plus a sign character (`✓`, `…`, `!`, `■`) plus the words from `RUN_WORDS` or `JOB_WORDS`; include an `aria-label` with the same words. Never carry state only by colour.
- `frontend/src/parts/cut.tsx`: export `function Cut(props: { scenes: readonly CutScene[]; selectedId: string | null; onSelect(id: string): void }): React.JSX.Element`, with `interface CutScene { id: string; title: string; seconds: number; state: JobStatus }`. Use `sceneWidths` to set each scene’s `style.flexBasis`/`width` percentage; show `secondsLabel(scene.seconds)` under each; select a scene by button click.
- `frontend/src/parts/player.tsx`: export `function Player(props: { src: string; captions: string; startSeconds: number; title: string }): React.JSX.Element`. Render `<video controls>` with `<track kind="captions" default>` built from a `Blob` of the WebVTT text returned by `useCaptions`; revoke the object URL on cleanup. On `loadedmetadata`, set `currentTime` to `startSeconds` so playback begins at the chosen scene. With reduced motion, do not autoplay or animate.
- `frontend/src/parts/scene-row.tsx`: export `function SceneRow(props: { scene: SceneRowData; onResume(change: components["schemas"]["ResumeScene"]): Promise<void> }): React.JSX.Element`, with `interface SceneRowData { id: string; title: string; state: JobStatus; attempt: number; nextTry: string | null; stuck: boolean; startSeconds: number }`. Render state words, attempt (`Attempt 2`), and next try (`Next try 14:03` or “No next try”). When stuck, render a prompt field labelled `New prompt`, a model field labelled `New model`, and a button `Resume scene`; submit only the values the person changed. On refusal, show the API message in words with the next action.
- `frontend/src/parts/history.tsx`: export `function History(props: { trail: components["schemas"]["AuditTrail"] }): React.JSX.Element`. Use `newestFirst` and list entries in words.
- `frontend/src/parts/trace.tsx`: export `function Trace(props: { trace: components["schemas"]["RunTrace"] }): React.JSX.Element`. Show each span’s name and `durationLabel(start, end)`.
- `frontend/src/pages/film.tsx`: export `function Film(props: { runId: string }): React.JSX.Element`. Use `useFilm(runId)`; render `<a href={film.download_url} download={`film-${runId}.mp4`}>Download film</a>` when available. Handle loading, error and no-film-in-words states.
- Cancel: use `Dialog` with the title “Cancel run?” and the sentence “Cancelling stops the run and keeps the clips and history already made.” Only the confirm button calls `useCancelRun`; dismissing sends nothing.
- Polling: rely on the `useRun` query from Phase 1. Add no timers in components.

**Definition of done:**
- [ ] `frontend/tests/film.test.tsx`, test `shows the next step as the main message`: proves spec 7. Fake `GET /api/runs/r1` with `next_step.headline` “Approve the script”; assert the level-1 heading has that name and the detail follows.
- [ ] `frontend/tests/film.test.tsx`, test `sizes the strip by length and names the seconds`: proves specs 8 and 9. Fake scenes of 10 s and 30 s; assert selected scene width percentages 25 and 75 and text `10 s` and `30 s`; assert the waiting scene has its state words and sign/pattern, not just a colour class.
- [ ] `frontend/tests/film.test.tsx`, test `has one row for each scene with state attempt and next try`: proves spec 10. Assert one row per scene, each state word, `Attempt 1`, and “Next try …” or “No next try”.
- [ ] `frontend/tests/film.test.tsx`, test `player starts at the picked scene and shows captions`: proves spec 11. Fake `GET /api/runs/r1/captions` with `WEBVTT\n\n00:00:10.000 --> 00:00:12.000\nA line.`; select the second scene; fire `loadedMetadata`; assert `video.currentTime` is the scene start and a captions track exists. Revoke the blob URL in cleanup.
- [ ] `frontend/tests/film.test.tsx`, test `history is newest first and durations are shown`: proves specs 12 and 13. Fake audit entries with old and new times; assert the new text appears first. Fake spans with 2 s and 1.5 s; assert both duration labels appear.
- [ ] `frontend/tests/film.test.tsx`, test `cancel asks first and only confirming posts`: proves spec 14. Click `Cancel run`; assert dialog text says what is kept and no fetch happened; dismiss and assert still no POST; open and confirm; assert one `POST /api/runs/r1/cancel`.
- [ ] `frontend/tests/film.test.tsx`, test `resume sends exactly prompt and model and shows refusals`: proves specs 15 and 16. Fill only a new prompt and assert body has prompt and no model; fill both and assert both; fake a refused resume and assert the refusal message and next-action words are visible.
- [ ] `frontend/tests/film.test.tsx`, test `film download is named film-run.mp4`: proves spec 17. Fake `GET /api/runs/r1/film` with `download_url`; assert the link’s `download` is `film-r1.mp4` and href is the returned URL.
- [ ] `frontend/tests/film.test.tsx`, test `run screen has no access fault`: call `expectNoAccessFault`.
- [ ] `frontend/tests/shell.test.tsx`, test `polls every 2 s until final and stops when hidden or after 401`: proves specs 32–35. With fake timers, let the run answer changeable, advance 2 s, assert another GET; then answer `completed` and assert no further GET. Set `document.visibilityState` to `hidden` and assert no GET; back to visible resumes if changeable. Answer 401, assert polling stops and the identity dialog appears; save a new token and assert polling resumes.
- [ ] `frontend/tests/shell.test.tsx`, test `keyboard reaches every control at 360 px and dialogs move focus`: proves spec 40. Set `window.innerWidth = 360`; tab through the run screen and assert each control takes focus; open cancel, assert focus is inside, close, assert focus returns to `Cancel run`.

**Verify:**
```bash
npm exec --workspace frontend -- vitest run tests/film.test.tsx tests/shell.test.tsx
npm run typecheck --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Phase 4: The script
<!-- phase: 4 -->
<!-- targets: frontend/src/app.tsx, frontend/src/pages/script.tsx, frontend/src/parts/changed-text.tsx, frontend/src/parts/decision.tsx, frontend/src/parts/scene-sheet.tsx, frontend/tests/script.test.tsx -->
<!-- frozen: frontend/src/domain.test.ts, frontend/tests/client.test.ts, frontend/tests/lib.test.ts, frontend/tests/fake-studio.ts, frontend/tests/studio.tsx, frontend/tests/start.test.tsx, frontend/tests/film.test.tsx, frontend/tests/shell.test.tsx, tests/conftest.py, tests/builders.py -->

**Goal:** `/runs/:id/script` shows the chosen version and its differences, keeps unsent words through newer versions, failed saves and other people’s decisions, and sends `revise`, `edit`, `approve` or `reject` only when the screen is in step with the selected version.

**Changes:**
- `frontend/src/app.tsx`: add route `/runs/:id/script` rendering `ScriptPage`.
- `frontend/src/pages/script.tsx`: export `function ScriptPage(): React.JSX.Element`. Use `useParams`, `useScript(id, version)`, and `useAudit(id)` for known versions. Render loading, empty (“This run has no script yet.”), `Problem`, and the full script. Keep `viewingVersion`, `compareVersion`, `ask`, `rejectReason`, open scene id, and per-scene `HeldText` in component state. Do not reset `ask` or scene text when query data changes. The decision area comes after the script text and before the buttons. Use `decisionBlock` before enabling approve/reject.
- `frontend/src/parts/changed-text.tsx`: export `function ChangedText(props: { difference: Difference }): React.JSX.Element`. Show `same` as plain text, `changed` as “Before: … Now: …”, `added` as “Added: …”, and `removed` as “Removed: …”. Render all scene, logline and character differences from `diffScript`.
- `frontend/src/parts/scene-sheet.tsx`: export `function SceneSheet(props: { scene: TextScene; open: boolean; onSave(text: string): Promise<void>; onClose(): void }): React.JSX.Element`. A form with a textarea labelled `Scene text`, button `Save scene`, and cancel. While open, the page treats the scene form as open and blocks every decision.
- `frontend/src/parts/decision.tsx`: export `function Decision(props: { policyAnswer: string; estimate: string; blockedReason: string | null; ask: string; rejectReason: string; onAsk(value: string): void; onRejectReason(value: string): void; onAskForChanges(): void; onApprove(): void; onReject(): void }): React.JSX.Element`. Render the policy answer and estimate before any button. Buttons: `Ask for changes`, `Approve script`, `Reject script`. Disable all decision buttons when `blockedReason` is not null and show that sentence. The reject button is disabled when `rejectReason.trim()` is empty. Approve is disabled while `ask.trim()` is not empty, with “Send or clear the change request first.” Source links use `sourceLinks` and are ordinary anchors. This is the decision block that moves under the text at phone width.
- `frontend/pages/script.tsx` decisions:
  - Ask for changes sends `POST /api/runs/:id/script` with `{ action: "revise", note: ask }`.
  - Saving a scene sends `{ action: "edit", scene: { id, text } }`.
  - Approve sends `{ action: "approve" }`.
  - Reject sends `{ action: "reject", reason: rejectReason }`; without a reason no request is sent.
  - A newer version keeps `ask` and all scene drafts; if an edit makes a new version while `ask` is unsent, show “Use this change request against version <n>” and carry the ask to that version.
  - A failed save keeps the scene text and shows the `ApiProblem` message plus what to do.
  - Someone else’s decision keeps the words in place; refresh `useScript`/`useAudit` but do not clear local text.
  - Block decisions while `viewingVersion !== latestVersion` or `openSceneId !== null`; show the `decisionBlock` sentence.

**Definition of done:**
- [ ] `frontend/tests/script.test.tsx`, test `shows the chosen version and differences in scenes logline and characters`: proves specs 18 and 19. Fake versions 1 and 2; select version 2 and compare with 1; assert scene, logline and character change words.
- [ ] `frontend/tests/script.test.tsx`, test `puts sources one click away`: proves spec 20. Fake evidence with a `download_url`; assert an anchor labelled with the source name has that href.
- [ ] `frontend/tests/script.test.tsx`, test `shows policy answer and estimate before decisions`: proves spec 21. Assert the policy answer and estimate appear before the first decision button in DOM order.
- [ ] `frontend/tests/script.test.tsx`, test `sends revise edit approve and reject`: proves specs 22–25. For each: click, inspect one `POST /api/runs/r1/script` body; assert `revise` carries the ask, `edit` carries the changed scene, `approve` carries approve, and `reject` carries the reason. Then click reject with an empty reason and assert no POST.
- [ ] `frontend/tests/script.test.tsx`, test `blocks decisions on an older version or an open scene form`: proves spec 26. Choose an older version, click approve, assert no POST and the waiting sentence. Open a scene form, click reject with a reason, assert no POST and the waiting sentence.
- [ ] `frontend/tests/script.test.tsx`, test `keeps unsent words through a newer version a failed save and another decision`: proves specs 27–29. Type into the ask field, make the query return a newer version, assert the text remains; save a scene with a 500, assert the scene text remains and the error says what to do; make the audit show another person’s approve, assert the ask remains.
- [ ] `frontend/tests/script.test.tsx`, test `offers an unsent wish against the version an edit makes`: proves spec 30. Type an ask, save an edit that returns version 3, assert the page offers the wish against version 3.
- [ ] `frontend/tests/script.test.tsx`, test `approval waits while a change request is written`: proves spec 31. Type in the ask field, attempt approve, assert no POST and the blocking sentence.
- [ ] `frontend/tests/script.test.tsx`, test `script screen has no access fault`: call `expectNoAccessFault`.
- [ ] `frontend/tests/script.test.tsx`, test `focus and reduced motion in the decision and scene sheet`: open `SceneSheet`, assert focus is in it, close and assert focus returns; with reduced motion mocked true, assert no motion class is applied.

**Verify:**
```bash
npm exec --workspace frontend -- vitest run tests/script.test.tsx
npm run typecheck --workspace frontend
```

**Attempt budget:** 3 failed attempts, then stop and revise this plan instead of retrying.

## Risks
- The `presign_get` signature change breaks any caller or fake that implements `ArtifactStore`; Phase 1’s `tests/artifacts/test_store.py`, `tests/api/test_film.py` and `npm run typecheck` catch it.
- S3 and the in-memory store could name downloads differently; Phase 1’s store test checks both the default and `save_as` path, and the API film test checks the browser-facing URL.
- The generated client could fall out of date after the backend edit; Phase 1’s `tests/test_ci.py` checks the `web` job’s stale-client command, and final CI runs the job.
- React type declarations are not named in Piece 13’s package list; Phase 1’s typecheck fails immediately if `@types/react` and `@types/react-dom` are missing.
- Exact response field names for `RunView`, `FilmScript`, `AuditTrail` and `RunTrace` are not in the facts; Phase 2–4 typecheck and tests will fail if the plan’s role-based names do not match `schema.ts`, so fix the names from the generated schema before coding the screens.
- Polling can keep running after a hidden tab, a 401, or a final state; Phase 3’s `shell.test.tsx` and Phase 1’s `pollDelay` tests catch it.
- Dialog focus and reduced motion are fragile in jsdom; Phase 2–4 dialog tests and `setup.ts` stand-ins catch missing focus return and motion suppression.
- Axe may report a fault on a screen with long text, tables or forms; each screen’s `expectNoAccessFault` test runs in Phase 2, 3 and 4.

## Open questions
- **Copy:** the design gives no exact labels. Assumption: plain verbs as written in Phase 2–4; a button says what happens and its confirmation says the same.
- **Token origin:** assumption — the person pastes the studio API token into the identity dialog, and there are no user accounts. The token is stored in `localStorage` only.
- **Token header:** the facts name `X-Studio-Actor` but not the token header. Assumption: `Authorization: Bearer <token>`; if `src/studio/api/app.py` uses another header, change `identityHeaders` and its test before coding the screens.
- **Start response id:** `start_run` has no shown return annotation. Assumption: it returns `RunView` and `runIdOf(view)` reads `view.run.id`; if the generated schema names the id elsewhere, use that field and update `runIdOf`.
- **Skipping approval:** the design shows **Skip script approval** with its meaning, but `start_run` has no parameter for it. Assumption: it is display-only in this change and is not sent. If it must change the run, a request field must be specified first.
- **Accepted and refused sources:** assumption — a refused submission reaches `/` as an `ApiProblem` whose message names the source, and the other chosen sources are shown as accepted. If one refusal covers the whole submission, spec 3 cannot be met as written.
- **Finished films on `/`:** assumption — `GET /api/runs` returns `RunPage.runs`, and a finished film is a run whose status is `completed`; they are listed newest first.
- **Model choices:** assumption — `ModelChoices` has `scripting` and `video` arrays of choices with `id` and a display name. If the generated schema names them differently, use the generated names in `start.tsx`.
- **Version list:** there is no shown route listing script versions. Assumption — versions are derived from the run’s audit trail (`useAudit`), and the latest version is the highest number seen.
- **Source link:** there is no shown source-download route. Assumption — the script response’s evidence entries carry a `download_url`; `sources.ts` uses that URL and adds no new route.
- **Captions shape:** `show_captions` returns a `Response`, not a Pydantic model. Assumption — it is WebVTT text; `useCaptions` returns `string` and `Player` builds a `Blob` track.
- **Exact component props and API field names:** the facts do not give the fields of `RunView`, `FilmScript`, `AuditTrail` or `RunTrace`, nor the props of the `parts/` files. Phase 2–4 use role-based names above; before coding, read `frontend/src/api/schema.ts` after generation and use its fields. Do not add `any` or casts.
- **`@types/react`:** Piece 13’s package list omits React type packages. Assumption — add pinned React 19.3.1-compatible `@types/react` and `@types/react-dom`, or keep existing pins if the repository already has them.
- **200 % zoom:** jsdom cannot prove zoom. Assumption — the 360 px keyboard test carries the width requirement, and 200 % is checked in the browser review described by the look-and-feel section.

## Hand back
When every phase is built and its Verify block passes:
1. Create `sdlc/features/013-agentos-piece-13-web-app/build-log.md` with one section per phase, in order. Head each
   one `## Phase <n>: <title>`, then list the files changed, the Verify command
   you ran and its result, and any deviation from this plan (or "none").
2. Commit it and push it to `feature/013-agentos-piece-13-web-app`.

Commit only this plan's targets and `build-log.md`. Leave every other file alone,
including other features' documents under `sdlc/features/`, even for formatting;
verification fails on any file outside the targets.

The pipeline waits for this file. Once it has a section for every phase, it
verifies the whole branch and opens the pull request.

