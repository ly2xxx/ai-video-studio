<!-- sdlc stage=intent model=deepseek-v4.1-flash:cloud from=idea,docs/design.md#rules-for-every-piece,docs/design.md#facts-the-plan-must-not-guess,docs/design.md#done,docs/phase-1.md#piece-5@8239fef -->
# Intent: Evidence retrieval

**Owner:** @ly2xxx · **Status:** proposed (approving the review gate approves it)

## Problem
The studio is meant to write from source material, but a brief alone gives it no way to ground a script in uploaded files. Without retrieval, every factual claim has to be taken on trust or copied by hand, which makes reviews slower and invites invented details. Writers and reviewers need the studio to look things up and show where each fact came from.

## Outcome
Once this is done, the studio can accept `.txt`, `.md` and `.pdf` sources for a run, store them safely as artifacts, load their text, embed and index it per run and per embedding model, and retrieve ranked evidence references that point back to the source file. The work belongs in `studio.artifacts` for artifact storage and keys and `studio.rag` for loading, embeddings, vector stores and indexing; embedding profiles are added to the existing catalog, settings and gateway factory. The approved LlamaIndex and pypdf dependencies support this.

## Done when
- Source artifacts can be stored, read, checked, listed in alphabetical order and deleted under per-run keys; a missing delete is harmless, the whole file name is percent-encoded so names in different folders stay distinct and path-like names stay contained, and empty or over-800-byte encoded names are refused.
- `.txt`, `.md` and `.pdf` sources load into text with named errors for unsupported, unreadable, encrypted, empty or over-2,000,000-character files; a byte order mark is dropped, NUL is removed, and characters UTF-8 cannot write are replaced.
- Mock, direct and LiteLLM embedding profiles are distinct and selectable, the default profile is mock, and the factory builds the right embedding; the hash embedding counts words (including Chinese and Japanese signs) and is never all zeros, while the OpenAI-compatible embedding asks in batches of 100, checks the answer, preserves response index order and surfaces named model errors.
- A run's evidence can be ingested and retrieved through an index: chunks use 256 tokens with 32 overlap, ingestion asks for embeddings first and then replaces all of that run's evidence, retrieval is filtered to the run and ordered by score then piece id, piece ids hash run/file/position, and source name metadata does not affect the score.
- Vector storage uses SQLite's simple store or a per-profile Postgres/pgvector table, creates that table on first use under an advisory lock, and the approved tests on both databases cover the right file first, another run's text never appearing, re-reading and reading fewer or nothing, long English and Chinese text with overlap, filename-independent scoring, old pieces surviving a failed model, four stores made at once, a second process reading what the first wrote, and each loader error.
- The existing tests still pass.

## Not in scope
Other file types, OCR, support for password-protected PDFs, upload HTTP endpoints or UI, wiring retrieval into scripting/policy/rendering, reranking or hybrid search, non-pgvector vector databases, run-state or audit changes, and user accounts.

## Open questions
None.

## Design
Written from these approved sections, which the spec and plan stages read word for word:
- `docs/design.md#rules-for-every-piece`
- `docs/design.md#facts-the-plan-must-not-guess`
- `docs/design.md#done`
- `docs/phase-1.md#piece-5`

