<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-2.md#piece-8@c3afcef -->
# Intent: Artifact store

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem

People upload source documents and later stages produce clips and films, but the only artifact store today keeps files in memory. Those files cannot be relied on across processes or restarts, and there is no single storage behavior shared by a laptop with MinIO and an AWS deployment. The cost is lost or inaccessible uploads and outputs, plus storage-specific code paths.

## Outcome

Every studio file goes through one `ArtifactStore` interface, with an in-memory implementation for tests and an S3-compatible implementation for MinIO and AWS. The studio builds the store from optional S3 settings, checks it for readiness, maps storage outages to a clear 503 response, and cleans up files when a run cannot be saved. The work belongs in `studio.artifacts`, with wiring in settings, the container, API errors/readiness and run start.

## Done when

- `boto3==1.45.8` is a runtime dependency, with `boto3-stubs[s3]==1.45.8` and `moto[s3]==5.2.7` for development; `ArtifactStore` adds `put_file`, `download_to` without leaving a partial file on failure, `presign_get` and `check`, plus `ArtifactStoreUnavailable`; both stores implement them, and `clip_key`, `film_key` and `temporary_prefix` produce the approved keys.
- `S3ArtifactStore` follows the approved S3 error mapping, delete/list behavior and bucket check, and `make_s3_client` follows the approved signature, timeout, retry, addressing-style and missing-region rules.
- Settings expose optional `s3_bucket`, `s3_region`, `s3_endpoint_url` and `s3_public_endpoint_url` with empty values as `None`, and no AWS key setting; `make_artifact_store` falls back to memory with a warning when no bucket is configured, `ensure_bucket`/its CLI works for MinIO, the container builds the store, and `/readyz` checks it.
- `ArtifactStoreUnavailable` during a request becomes the 503 `storage_unavailable` response with the approved message, and `RunService.start` deletes stored files when saving a file or the run fails, keeps them when the run was saved or cannot be determined, and raises the first error.
- The approved artifact tests cover both stores, the S3 edge cases, the factory, uploads while storage is out, and the start clean-up.
- The existing tests still pass.

## Not in scope

- Creating or managing the AWS bucket outside the approved MinIO `ensure_bucket` helper; AWS bucket creation remains Terraform’s job.
- Any AWS-key setting, real AWS credentials in the repository, or lifecycle-rule implementation; only the `temporary_prefix` helper is provided.
- Changing rendering, graph or frontend behavior beyond the described readiness, upload outage handling and run-start cleanup.
- Retention, garbage collection or deletion workflows beyond the specified store operations and cleanup.

## Open questions

None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/design.md#done`
- `docs/phase-2.md#piece-8`

