# The film

Clips in, one MP4 and its captions out, and a rule about failure: whatever FFmpeg does becomes a state the rest of the
studio understands, with a sentence a person can act on.

Open [how the clips become a film](film-data-flow.html) for the picture. It is a standalone page, made from this
repository at `39a75ac`, and it works offline.

## What the step hands over

`assemble_film` asks the store which clips count, then calls the assembler
([nodes.py#L182-L187](../../graph/nodes.py#L182-L187)):

```python
clips = clips_that_count(self._store.list_jobs(run.id), self._store.list_results(run.id))
self._assembler.assemble(run, script, clips)
```

`FilmAssembler` holds two things and nothing else: the artifact store and a `FilmJoiner`
([assembler.py#L13-L16](../assembler.py#L13-L16)). It knows no models, no database and no queue.

## The order things happen

| What | Line |
| :-- | :-- |
| one pair of narration and seconds per scene, in script order | [L20](../assembler.py#L20) |
| a `TemporaryDirectory` whose name starts with `film-` | [L21-L22](../assembler.py#L21-L22) |
| each clip downloaded into it, named after its scene | [L23](../assembler.py#L23), [L29-L31](../assembler.py#L29-L31) |
| the join, written to `film.mp4` inside the folder | [L24-L25](../assembler.py#L24-L25) |
| the film stored under `film_key(run, version)` as `video/mp4` | [L26](../assembler.py#L26) |
| the captions stored under `captions_key(run, version)` as `text/vtt` | [L27](../assembler.py#L27) |
| the folder deleted, on the way out of the `with` | [L21](../assembler.py#L21) |

The docstring makes the promise explicit: "Done twice, it leaves the same two files"
([L19](../assembler.py#L19)) — because both keys come from the run and the script version, not from a timestamp.

## The joiner

`FilmJoiner` is a protocol with one method, and its docstring is where the failure rule is written: it "raises
`AssemblyFailed` when these clips make no film, now or later" and "may leave files of its own beside `destination`"
([joiner.py#L22-L26](../joiner.py#L22-L26)).

`FfmpegJoiner.join` ([L33-L45](../joiner.py#L33-L45)) writes a concat list of `.mov` parts beside the destination
([L35-L37](../joiner.py#L35-L37)), then runs FFmpeg once per clip to reshape it ([L39-L40](../joiner.py#L39-L40)) and
once to concatenate ([L41](../joiner.py#L41)). One clip at a time is the reason a long film needs no more memory than a
short one ([L34](../joiner.py#L34)).

What `_shape` guarantees for every clip ([L48-L61](../joiner.py#L48-L61)):

- both sides of the resolution rounded down to an even number, because H.264 wants even numbers ([L50](../joiner.py#L50));
- scaled, padded, one sample aspect ratio, 24 frames, `yuv420p` ([L51-L54](../joiner.py#L51-L54));
- the clip's own sound if it has one, silence otherwise ([L56-L57](../joiner.py#L56-L57));
- exactly the seconds it was paid for, with the last frame held if the clip came back short
  ([L49](../joiner.py#L49), [L58](../joiner.py#L58));
- `libx264`, `-preset veryfast`, `-crf 20`, 48 kHz stereo into a `.mov` ([L59-L60](../joiner.py#L59-L60)).

The concatenation copies the streams and moves the index to the front ([L64-L68](../joiner.py#L64-L68)).

## What FFmpeg tells us, and what we do with it

[ffmpeg.py](../ffmpeg.py) runs FFmpeg as a process of its own, never through a shell, so no file name can become a
command ([L25-L35](../ffmpeg.py#L25-L35)), in a session of its own so that Ctrl-C reaches the studio and not the encoder
([L34](../ffmpeg.py#L34)), with a five minute limit ([L21](../ffmpeg.py#L21), [L39-L42](../ffmpeg.py#L39-L42)).

It sorts every bad ending into two classes ([L47-L51](../ffmpeg.py#L47-L51)):

| Class | When | Where |
| :-- | :-- | :-- |
| `FfmpegFailed` | FFmpeg ended by itself, code 1 to 254, and the disk was not full: a bad file, a bad filter | [L8-L9](../ffmpeg.py#L8-L9), [L49-L50](../ffmpeg.py#L49-L50) |
| `FfmpegStopped` | it never got to the end: could not start, timed out, killed | [L12-L13](../ffmpeg.py#L12-L13), [L36-L37](../ffmpeg.py#L36-L37), [L41-L42](../ffmpeg.py#L41-L42), [L44-L46](../ffmpeg.py#L44-L46) |

`STOPPED_BY_A_SIGNAL = 255` and the `ENOSPC` check are what separate "these files are wrong" from "the machine was"
([L16-L17](../ffmpeg.py#L16-L17), [L49](../ffmpeg.py#L49)). Either way the last thousand characters of FFmpeg's words
travel with the exception ([L51](../ffmpeg.py#L51)).

The joiner then makes the distinction useful ([L42-L45](../joiner.py#L42-L45)): `FfmpegStopped` is let through untouched,
`FfmpegFailed` becomes `AssemblyFailed`. So "the clips can't be joined" and "the machine was busy" arrive as different
things.

## Failure as a state with a next step

1. `AssemblyFailed` is in `STOPS_THE_RUN` ([runner.py#L27](../../graph/runner.py#L27)) — the list of errors a person can
   mend or nobody can.
2. `_advance` catches it around the graph invocation ([L97-L110](../../graph/runner.py#L97-L110)).
3. `_fail` writes the run's end: `RunStatus.FAILED` and the exception's sentence as `stop_reason`, in one transition
   ([L134-L137](../../graph/runner.py#L134-L137)).
4. `next_step` reads that back for the page: headline "The run failed", the reason, and how many clips are kept
   ([next_step.py#L65-L66](../../domain/next_step.py#L65-L66)).

Anything that is *not* in `STOPS_THE_RUN` leaves the run exactly where it is, for the next try ([runner.py#L27](../../graph/runner.py#L27)).
That is what makes `FfmpegStopped` a state rather than an ending: the same step runs again later, and the clips are still
in the store.

Two smaller consequences worth knowing:

- The run's `FAILED` state offers no action button, only the reason and the kept clips
  ([next_step.py#L65-L66](../../domain/next_step.py#L65-L66)); moving on means a new run, because an assembled film is
  the last thing the workflow does.
- The clips are fetched before the join and the film is uploaded before the folder is deleted, so a crash in between
  costs a re-download, never a re-render.

## The files

| File | What it is |
| :-- | :-- |
| `assembler.py` | Takes the clips from the store, calls the joiner, puts the film and its captions back. |
| `joiner.py` | `AssemblyFailed`, `Clip`, the `FilmJoiner` protocol and the FFmpeg implementation with its filters. |
| `captions.py` | Narration and seconds into WebVTT, one cue per scene ([L7-L14](../captions.py#L7-L14)). |
| `../ffmpeg.py` | The process: no shell, its own session, a timeout, and the two ways it can fail. |
