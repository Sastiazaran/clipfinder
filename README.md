# Clipfinder

**Resumen.** Clipfinder toma un video largo — un enlace de YouTube o un archivo local — y devuelve los mejores momentos de 30 a 60 segundos para cortar como Shorts o TikToks. Si el video ya tiene subtítulos, los usa; si no, transcribe en local con Whisper. Cada clip sale con tiempos, título, motivo y un desglose de puntaje, en JSON y en Markdown. Sin clave de API, un puntaje heurístico permite correr la herramienta y las pruebas sin red.

Clipfinder is a small ranking tool for two content bots that cut vertical clips out of long videos. Give it a YouTube URL, a local video or audio file, or a timestamped transcript. It returns the 5–10 stretches, 30–60 seconds each, that can stand alone. The bots should read `clips.json` and can check it against `clipfinder/schema.json` (schema 1.0.0). Nothing here calls a paid API unless you set `XAI_API_KEY`.

## What it does

1. **Transcript.** YouTube captions first (`youtube-transcript-api`, then yt-dlp json3 if that client is blocked). Word or segment timestamps are kept. A local media file is transcribed with [faster-whisper](https://github.com/SYSTRAN/faster-whisper) on CPU, which is an optional extra so the default install does not download a model. A `.json` transcript skips both.
2. **Windows.** Speech is split on sentence boundaries (and on a real pause when captions have no periods). Candidate windows are 30–60 seconds, snapped to those boundaries. A sentence longer than the max is split on words.
3. **Score.** Five dimensions, each from 0 to 1: hook, self-contained context, payoff, emotion, quotability. The overall score is a weighted sum. Grok scores a diverse shortlist of at most 32 windows when `XAI_API_KEY` is set. Otherwise a deterministic heuristic does the same job.
4. **Pick.** Highest score first, dropping anything that overlaps a clip already kept. Touching edges are allowed. `--top 8` is a ceiling: a short episode may return fewer clips because a sixth window would overlap or fall outside 30–60 seconds.
5. **Write.** `clips.json` for the bots, `clips.md` for a person, and an ffmpeg (or yt-dlp + ffmpeg) command per clip that scales the cut to 9:16.

## Architecture

```mermaid
flowchart TD
  input[URL, media file, or transcript JSON]
  input --> route{What arrived?}
  route -->|YouTube URL| captions[youtube-transcript-api, then yt-dlp json3]
  route -->|Media file| whisper[faster-whisper, local]
  route -->|Transcript JSON| parsed[Parsed segments]
  captions --> words[Words with start and end]
  whisper --> words
  parsed --> words
  words --> sentences[Sentence boundaries]
  sentences --> windows[Windows of 30 to 60 seconds]
  windows --> choose{XAI_API_KEY set?}
  choose -->|yes, scorer auto or grok| grok[Grok scores a shortlist of 32]
  choose -->|no, or scorer heuristic| heuristic[Heuristic scorer]
  grok --> pick[Drop overlaps, keep top N]
  heuristic --> pick
  pick --> jsonOut[clips.json]
  pick --> mdOut[clips.md]
  pick --> cut[ffmpeg or yt-dlp command]
  pick --> bq[BigQuery, off unless --bq]
```

## Setup

Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Optional extras:

```bash
pip install -e ".[whisper]"   # local transcription
pip install -e ".[bq]"        # BigQuery inserts
```

The whisper extra pins `av>=11,<19`. faster-whisper 1.2.1 still passes `metadata_errors` to `av.open`, and PyAV 19 removed that argument, so a fresh install without the pin fails before any audio is decoded. Drop the pin once a faster-whisper release includes the PyAV 19 fix.

Copy `.env.example` if you want Grok or BigQuery. Do not commit real keys. `.env` is gitignored; this repo never reads a key out of a file by itself, only from the environment.

| Variable | Default | Role |
| --- | --- | --- |
| `XAI_API_KEY` | unset | Turns on the Grok scorer for `--scorer auto` |
| `XAI_MODEL` | `grok-4.7` | Model id sent to the API |
| `XAI_BASE_URL` | `https://api.x.ai/v1` | OpenAI-compatible base URL |
| `CLIPFINDER_BQ_PROJECT` | unset | GCP project. `GOOGLE_CLOUD_PROJECT` is the fallback |
| `CLIPFINDER_BQ_DATASET` | `clipfinder` | Dataset. Tables are created from `sql/schema.sql`, not by the writer |

`--scorer auto` uses Grok when the key is set and falls back to the heuristic if the call fails. `--scorer grok` fails the run instead of hiding the outage. `--scorer heuristic` never touches the network.

## CLI

```bash
clipfinder clipfinder/fixtures/sample_transcript.json --top 8 --min 30 --max 60 --out ./out
clipfinder "https://www.youtube.com/watch?v=VIDEO_ID" --top 8 --out ./out
clipfinder episode.mp4 --language en --whisper-model small --out ./out
clipfinder episode.json --scorer grok --model grok-4.7 --bq --out ./out
```

The positional argument is a YouTube URL (watch, youtu.be, shorts, embed, or live), an 11-character video id, a media file (`.mp4`, `.mkv`, `.webm`, `.mov`, `.m4v`, `.mp3`, `.wav`, `.m4a`, `.flac`, `.aac`, `.ogg`), or a transcript JSON file. `--min` and `--max` are seconds. Output is `./out/clips.json` and `./out/clips.md`.

Transcript JSON looks like the committed fixture: a title, a language, and segments with `text`, `start`, and `end`. Optional `words` arrays override the even spacing Clipfinder uses when a caption has no word timing.

## Web

```bash
uvicorn clipfinder.webapp:app --host 127.0.0.1 --port 8741
```

Open the page, paste a YouTube URL, or run the sample episode. The sample is the fixture transcript scored on the machine. It does not call YouTube. Local files stay on the CLI, because that is where Whisper runs. API docs are at `/docs`. `GET /api/demo` and `POST /api/clips` return the same JSON as the CLI.

The form defaults to the heuristic so a public demo does not spend API credit. Choose "Auto" or "Grok only" when a key is configured.

## Scoring

Weights, in `params.weights` on every result:

| Dimension | Weight | What it is looking for |
| --- | --- | --- |
| Hook | 0.28 | The first sentence is a question, a concrete claim, or an imperative, and does not start with "and" or "anyway" |
| Payoff | 0.22 | The last sentence lands: a cue such as "that is why" or "the fix", a short closer, a number |
| Self-contained | 0.18 | A question is answered inside the window, the ending is a full sentence, and the clip is long enough to make sense |
| Quotability | 0.18 | A line of 5–16 words that is specific, contrastive, or charged |
| Emotion | 0.14 | Charged vocabulary, exclamation, and a speaking rate that is not a crawl |

Speech rate is only a proxy for energy. It is not loudness, because a transcript has no audio levels. The heuristic is a ranking aid for offline runs and tests. It is not a forecast of views. Grok is asked for the same five numbers plus a title and a one-sentence reason. The overall score is always the weighted sum, so a bot can compare runs.

Grok is called at `POST {XAI_BASE_URL}/chat/completions` with `temperature` 0. That is the OpenAI-compatible endpoint. The key is sent as a bearer token and is not written into errors, logs, or the output files.

## Output

`clips.json` is schema 1.0.0. Required top-level fields: `schema_version`, `run_id`, `source`, `params`, `stats`, `clips`. Each clip has:

| Field | Meaning |
| --- | --- |
| `rank` | 1 is the highest score. The list is not chronological |
| `start`, `end` | `HH:MM:SS.mmm`. Hours can pass 99 |
| `start_seconds`, `end_seconds`, `duration_seconds` | The same cut, in seconds, rounded to the millisecond so they match the clock strings |
| `title` | A hook line |
| `reason` | One sentence |
| `excerpt` | The transcript of the window, capped at 1500 characters |
| `score` | Weighted sum, 0 to 1 |
| `score_breakdown` | `hook`, `self_contained`, `payoff`, `emotion`, `quotability` |
| `youtube_url` | `watch?v=…&t=…` when the source is YouTube, otherwise null |
| `ffmpeg_command` | A 9:16 cut. YouTube sources use `yt-dlp --download-sections` and then scale. Audio files skip the frame filter. A transcript with no media file uses the literal input name `INPUT` |

`run_id` is 32 hex characters and matches the BigQuery rows from that run. `params.notes` explains a fallback ("no API key", "Grok failed", "nothing fit the duration"). `stats` counts sentences, candidate windows, and selected clips.

Validate a file with any JSON Schema draft 2020-12 tool against `clipfinder/schema.json`.

## Sample output

This is a real run of the offline path. The fixture is an original five-minute monologue, "The eleven-second rule", not a downloaded video. `--top 8` returns five clips: after the highest-scoring windows are kept, no sixth non-overlapping 30–60 second stretch is left.

```bash
clipfinder clipfinder/fixtures/sample_transcript.json --top 8 --min 30 --max 60 --out ./out
```

```text
Wrote ./out/clips.json and ./out/clips.md (5 clips, scorer=heuristic).
```

| Rank | Score | Start | End | Title |
| --- | --- | --- | --- | --- |
| 1 | 0.791 | 00:00:00.000 | 00:00:42.273 | What if the best moment in your video is the one you buried at minute forty? |
| 2 | 0.669 | 00:02:03.104 | 00:02:55.135 | Last March we cut one story four ways. |
| 3 | 0.491 | 00:03:14.366 | 00:03:59.797 | You do not need a new camera. |
| 4 | 0.378 | 00:01:03.923 | 00:02:02.824 | I am going to say the quiet part out loud. |
| 5 | 0.322 | 00:04:04.030 | 00:04:39.641 | Vertical is a frame, not a strategy. |

Rank 1 opens on the hook. Rank 5 slides into the logistics outro and scores lowest. Rank 4 starts in a dull meeting because the stronger cut of that region overlaps rank 2, and overlapping clips are dropped on purpose. `run_id` changes every invocation. One clip, as written to `clips.json`:

```json
{
  "rank": 1,
  "start": "00:00:00.000",
  "end": "00:00:42.273",
  "start_seconds": 0.0,
  "end_seconds": 42.273,
  "duration_seconds": 42.273,
  "title": "What if the best moment in your video is the one you buried at minute forty?",
  "reason": "Opens on \"What if the best moment in your video is the one you buried at minute forty?\" and gives the viewer a reason to stay immediately.",
  "excerpt": "What if the best moment in your video is the one you buried at minute forty? Nobody tells you this, but viewers decide in eleven seconds. Not a minute. Eleven. Here is the mistake that kills an otherwise brilliant interview. You open with the guest's résumé, and the punchline is still in the next county. Stop doing that. The first line has to be a reason to stay, not a reason to be polite. If the opening needs context, it is not an opening. Everything before the point is a tax on attention.",
  "score": 0.7908,
  "score_breakdown": {
    "hook": 0.85,
    "self_contained": 0.82,
    "payoff": 0.66,
    "emotion": 0.7,
    "quotability": 0.9
  },
  "youtube_url": null,
  "ffmpeg_command": "ffmpeg -y -ss 0.000 -to 42.273 -i INPUT -vf 'scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920' -c:v libx264 -preset veryfast -crf 20 -c:a aac -b:a 160k -movflags +faststart clip-01.mp4"
}
```

The matching Markdown section:

```markdown
## 1. What if the best moment in your video is the one you buried at minute forty?

`00:00:00.000`–`00:00:42.273` · 42.3s · score 0.791

Opens on "What if the best moment in your video is the one you buried at minute forty?" and gives the viewer a reason to stay immediately.

| Dimension | Score |
| --- | --- |
| Hook | 0.850 |
| Self-contained | 0.820 |
| Payoff | 0.660 |
| Emotion | 0.700 |
| Quotability | 0.900 |
```

With no key, `params.notes` is `["XAI_API_KEY is not set; used the heuristic scorer."]`. `params.model` is null. `stats` on this run is 64 sentences, 352 candidate windows, 5 selected.

## BigQuery

Export is off unless you pass `--bq`. The writer inserts into two tables and does not create them. Run `sql/schema.sql` once (replace `your_project`) and use `sql/queries.sql` as a starting point for later analysis.

- `transcripts` — one row per caption segment
- `candidates` — every scored window, including the ones that were not selected. Score columns live here. `rank` is null when `selected` is false
- `clip_scores` — a view of the selected rows

There are no GCP credentials in this environment. Tests build the row payloads and talk to a fake client, and they check that the column names still match `sql/schema.sql`.

## Tests

```bash
pytest
```

The suite covers sentence windows, overlap removal, timestamp formatting, the heuristic, the JSON schema (including the fixture, end to end), the Grok request shape with a mocked HTTP client, the BigQuery row builder, the CLI, and the demo API. Nothing in the tests calls YouTube, Grok, or BigQuery. An `XAI_API_KEY` in the environment is removed for the duration of the suite. GitHub Actions runs the same `pytest` on Python 3.12.

## Layout

```text
clipfinder/            library, CLI, web page, JSON schema, sample transcript
sql/schema.sql         BigQuery tables and the clip_scores view
sql/queries.sql        a few analysis queries
tests/                 pytest, no network
```

## Limits

- YouTube can block datacenter IPs before any caption track or media URL is returned. Both `youtube-transcript-api` and yt-dlp hit that wall, including alternate player clients. When that happens, pass a local file and use the whisper extra.
- The heuristic confuses sponsor reads and giveaways with real moments. A short question, the word "don't", or a self-contained ad script can outrank the point of the video. Back-to-back sentences of one rant also become two clips when they do not overlap.
- The heuristic does not know the picture, the music, or whether a face is on screen. It is a ranking aid, not a forecast of views.
- Whisper downloads model weights on first use. The default size is `small`. A local audio file is trimmed as audio; the 9:16 crop is for video.
- Selected clips do not overlap, so a good moment next to a better one is dropped.
- Sentence snapping can land a few seconds inside the 30–60 range instead of exactly on the boundary you typed.
- The web page accepts YouTube URLs and the sample. It will not read files off the server.

MIT. See `LICENSE`.
