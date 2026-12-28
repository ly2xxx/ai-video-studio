<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/pictures.md#rules-for-every-piece,docs/pictures.md#facts-the-plan-must-not-guess,docs/pictures.md#piece-1@9a46be9 -->
# Intent: The image model and a gateway that draws

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
A creator using the studio can ask for scripts and video, but not for a picture: the model catalog offers scripting, embedding and video only. That leaves picture-making unreachable, gives the offline demo no way to draw, and would force later picture features to use a separate mechanism. It also keeps the LiteLLM proxy from offering the same shared route for pictures that it offers for the other model kinds.

## Outcome
Images become a fourth model kind in the studio's catalog and gateway factory, alongside scripting, embedding and video. A prompt can be turned into a picture by an offline mock with no key or by the LiteLLM proxy, and callers receive picture bytes with a detected media type or a studio model error.

## Done when
- The default catalog and LiteLLM configuration expose an offline `mock` image model and a `litellm` image model named `studio-image`, with the LiteLLM entry noting that each picture is paid for.
- Image choices are offered to clients with only `id` and `label`, and the regenerated OpenAPI contract and frontend schema carry them with no diff in CI.
- A prompt sent through the offline gateway returns a PNG at the selected profile's size, and the same prompt returns the same bytes.
- A prompt sent through the LiteLLM gateway asks for one image with that prompt, the profile's model and size, returns JPEG, PNG or WebP bytes with the right media type, keeps a non-blank revised prompt, and reports provider or unusable-answer failures as studio model errors.
- The image gateway and catalog tests cover media-type detection, the mock's PNG and size, the HTTP request body and replies, the HTTP errors, both catalog profiles, and the image choices.
- The existing tests still pass.

## Not in scope
- A picture as input for a script or a run, a picture book, a budget or policy decision for pictures, deleting or editing a picture, more than one size in the screen, tracing an image call, a second queue, a new dependency, and any change to the video path or to `studio-video`.
- An API route, screen, or artifact-storage step that shows or saves a drawn picture; this piece stops at the image model and the gateway that draws.
- A frontend flow for entering a prompt or displaying the result.

## Open questions
- The idea says a person's prompt becomes a picture, but piece 1 only provides the model and gateway. Assumed that no user-facing route or screen is added until a later piece.
- The idea does not say where a drawn picture is kept. Assumed the gateway returns it to its caller, and storing it under an artifact key belongs to the piece that exposes the picture.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/pictures.md#rules-for-every-piece`
- `docs/pictures.md#facts-the-plan-must-not-guess`
- `docs/pictures.md#piece-1`

