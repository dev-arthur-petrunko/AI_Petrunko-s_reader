# Petrunko's Reader

Web app that converts Markdown into a beautifully formatted single-page site with high-quality TTS (Microsoft Neural voices via edge-tts + Piper TTS for Ukrainian) and click-to-read functionality.

## Screenshots

![Editor](screenshots/01-start.png)
![Reading mode with player](screenshots/02-reading.png)
![Tables](screenshots/03-table.png)
![Code highlighting](screenshots/04-code.png)
![Mobile](screenshots/05-mobile.png)

## Features

### Markdown Editor
- Code-editor style input area with syntax dots and character counter
- Full GFM support: headings, bold, italic, inline code, code blocks, lists, tables, blockquotes, links, images, horizontal rules
- GFM tables rendered as styled HTML tables with alternating row backgrounds
- Code blocks syntax-highlighted with highlight.js (Atom One Dark theme)
- `Ctrl+Enter` shortcut to open reading mode
- 4 built-in samples: Markdown, Python code, Table, Article
- Text saved to localStorage between sessions

### Reading Mode
- Clean typographic layout with Merriweather serif font, justified text, proper margins
- Article rendered in a card with subtle shadows
- Word count and auto-detected language shown in header
- Back button to return to editor
- Reader settings: font size (A−/A+), line spacing, column width — saved to localStorage. Column width defaults to a wide 1100px layout, with 820px / 1100px / 1400px / full-screen options.
- Table of contents dropdown (headings) + previous/next paragraph buttons in the TTS bar
- Keyboard shortcuts: `Space` — play/pause, `←`/`→` — previous/next paragraph, `Esc` — stop
- Export the whole text as MP3 (⬇ MP3) — audio concatenated chunk by chunk

### Responsive Design
- Mobile-first responsive layout: adapts from 320px phones to desktop
- Breakpoints at 900px (tablet) and 600px (phone)
- TTS bar compacts on smaller screens
- Native `<select>` dropdowns styled with dark backgrounds + SVG arrows

### Click-to-Read
- Every paragraph, heading, and list item is individually clickable
- Click any element to start TTS reading from that exact point
- Purple left-border indicator highlights the currently playing chunk
- Auto-scroll follows the voice position

### TTS (Text-to-Speech)
- **edge-tts** backend — Microsoft Azure Neural voices, 80+ voices across 22 languages
- Voice selector dropdown showing voice name + gender (Male / Female)
- Voice preference saved to localStorage
- Auto-detect language from text content, pre-select matching voice
- 6 speed presets: 0.7x — 1.5x
- Progress bar with percentage and chunk counter
- Play / Pause / Resume / Stop controls
- Markdown syntax cleaned before TTS (no reading `#`, `|`, backticks, links, images)
- Fallback to browser `speechSynthesis` API when backend unavailable (auto-recovers back to edge-tts)
- Transient TTS errors (429 / 5xx / network / timeout) are retried with backoff instead of dropping to a bad voice. Each request is bounded twice: server — two edge-tts attempts with `asyncio.wait_for` (10s each), client — `AbortController` (9s, then 26s), so a hung request never freezes reading; if a paragraph still fails, the browser voice continues **from the failed segment** (no replay of what was already heard) and the next paragraph tries edge-tts again
- Server-side de-duplication: a retry that arrives while the same text is still being synthesised waits for that job and returns the cached result instead of starting a second synthesis (cache writes are atomic)
- **Mobile-friendly**: autoplay policy handled by audio unlock on first tap, works on iOS Safari / Android Chrome
- **Mixed-language**: English words inside non-English text are spoken by an English voice (toggle "EN" in the player), gender-matched to the selected voice
- Audio caching by SHA-256 hash of (text + voice + rate + pitch)
- Offline audio cache in browser Cache Storage (`preader_tts`) — repeat playback works without a network
- Auto-cleanup of cached files older than 7 days + cache size cap (800 files)
- Word highlighting paced by word length and speed, so longer words are highlighted proportionally longer

### Player reliability (pause, voice, paragraph flow)

The reader has two engines — the edge-tts stream over `<audio>` and, as a fallback,
the browser's `speechSynthesis`. The player treats the boundary between paragraphs
as a first-class state, so the engine handoff never leaves two things talking at once:

- **Pause that actually holds.** Pausing sets an explicit `ttsPaused` flag instead of
  relying on `audio.paused`. A segment that finishes downloading while paused is not
  auto-played — it is started by the next "Resume", so the position freezes where the
  user left it and continues from that exact point (the already finished segment is
  never restarted).
- **One voice at a time.** On the fallback path, the edge-tts audio is stopped before
  `speechSynthesis.speak()` is issued, and the edge playback chain is cancelled by mode
  gate — previously both tracks could overlap, which was the "scary voice". Browser voice
  selection is matched by locale (exact `uk-UA`, then base `uk`) from a `getVoices()`
  cache instead of falling back to whatever default voice the browser picked.
- **No lost words on segment errors.** If an English-voice segment fails, the same text is
  retried with the main voice instead of being skipped, so no words disappear from the
  reading.
- **No repeats on fallback.** `TTS_TIMEOUT` / `TTS_OFFLINE` / "all segments failed" resume
  the browser voice at the character offset of the failed segment rather than at the start
  of the paragraph, with word highlighting shifted accordingly. Trailing punctuation is
  never split into its own segment.
- **Bounded browser fallback.** `speechSynthesis` utterances carry a watchdog (text-length
  estimate) so a swallowed `onend` can't stall paragraph progression, and generation
  tokens prevent stale callbacks from resuming an older passage.
- **Falls back to the paragraph, not the whole document.** On `TTS_TIMEOUT` /
  `TTS_OFFLINE` / "all segments failed" the browser voice continues **from the character
  offset of the failed segment to the end of that paragraph** (`readBr(start)`), with word
  highlighting shifted accordingly. Previously the fallback grabbed the entire remaining
  document, so the voice appeared to read unrelated text and jump ahead on short articles.
- **Changing text never keeps the old audio.** Opening the reader now stops playback and
  revokes every loaded segment (`ttsStop()` + `chunkLoaders` reset); a render generation
  token (`renderGen`) makes rapid re-opens apply only the last text, so stale blob URLs
  from the previous document can no longer be played over the new one.
- **Stop is final.** `ttsStop()` bumps `ttsGeneration`, so pending retries (400 ms backoff)
  can't resurrect playback after Esc/Stop.
- **Resume continues mid-paragraph.** Voice/speed/EN-toggle changes restart from the saved
  character offset (`curChunkChars`), snapped to a word boundary with an in-segment seek —
  the paragraph is not re-read from the start and no word starts half-cut.
- **A segment failure is never a silent skip.** `onerror` on `<audio>` used to count as
  "played" and jump to the next segment — an aborted load or a revoked blob URL made whole
  paragraphs disappear. Now a real media error retries that exact segment once, then hands
  the paragraph to the browser voice at the failure offset; `code 1 (ABORTED)` is ignored
  because it comes from our own `load()`, and a stall watchdog (35 s without
  start/`ended`) retries instead of freezing. `ended` is also detected in the highlight
  tick, so a swallowed event can't hang the reading.
- **Render indicator.** Opening a text over 120k chars shows a sweep progress overlay
  synchronously before the render (the render blocks the JS thread for seconds, so a
  deferred indicator would never paint — the sweep runs on the compositor via CSS
  animation) and completes with 100% + fade-out when chunks are ready. Small texts don't
  flash it.
- **No silent skips — ever.** A failing segment is retried once at the same spot, then the
  paragraph is handed to the browser voice at the failure offset; media errors from our own
  `load()` (code 1 ABORTED) are ignored, a 35 s stall watchdog retries instead of freezing,
  and a swallowed `ended` is detected in the highlight tick. Chunks are filtered with a
  Unicode-aware script test (Cyrillic of *any* language counts, Latin-with-accents too) —
  previously a Russian-only paragraph failed the filter and was never read at all.
- **Highlight tracks real positions.** Segment offsets in a paragraph are located with
  `indexOf` (the naive sum of lengths dropped inter-segment spaces and drifted the highlight
  by words); the word index is `chunk offset + words before segment + word in segment`,
  and resume positions snap to word starts.
- **Language switches are seamless.** The next two segments are prefetched while the
  current one plays, so a ru→en/uk→en boundary synthesises ahead of playback (measured
  gap: single-digit milliseconds). The browser fallback picks the utterance language from
  the actual segment text (not only the saved locale) and falls back through sibling
  languages (uk↔ru) before giving up, so a mixed text never reads in a wrong/broken voice.
- **The voice never bounces.** On a network blip the same segment is retried once (a single
  dropped request no longer flips the voice), then the player reads with the browser voice
  and returns to edge only after 8 consecutive clean paragraphs AND a 45 s cooldown, at most
  once per session — no browser↔edge ping-pong that reads as "the voice keeps changing".
  Chunks where Latin is under 35 % of letters are not split across languages, so
  abbreviation-heavy notes don't switch voices per word.
- **Warm start, no waiting.** When the render finishes the first three paragraphs start
  synthesising immediately — pressing "Read" hits the server cache/in-flight dedup instead
  of waiting 9–14 s on paragraph one (status shows ⏳ meanwhile). The next two whole
  paragraphs are prefetched while the current one plays (measured inter-paragraph gap:
  5–15 ms). The local server and Render's gunicorn run multithreaded so prefetch requests
  don't queue behind each other.
- **Small chunks, notes read as notes.** Chunks are capped at 40 words / 1400 chars (was
  70/2400): a smaller slice synthesises within the timeout (a 400-word chunk could exceed
  43 s and fall back to the browser voice — the "broken voice"), pauses nothing big on
  an error, and only holds a short piece at pause. For raw notes/minutes, single line
  breaks and tab-indented lines used to collapse into one giant paragraph in `marked`;
  `formatForTts` turns prose line breaks into `<br>` (each line reads as its own sentence)
  and drops tab-fences so non-code indents never render as a `<pre>` code block — while
  leaving list/table markers alone so the on-screen Markdown isn't corrupted. Table
  separator rows and bullet markers are cleaned only in the raw fallback so they aren't
  spoken aloud. English-voice splitting ignores runs of fewer than 4 Latin letters, so a
  note full of abbreviations doesn't ping-pong between voices per word.
- **Collision-resistant browser cache key.** The Cache Storage key mixes text length with
  two 32-bit hashes (FNV-1a + multiply-31); a single 32-bit hash could collide on large
  books and serve one segment's audio for another.

See `playEdge`, `playSegments`, `readBr`, `edgeSpeak` in `static/index.html`.

### Piper TTS (Local Ukrainian Voices)
- **Piper** engine — fully local, free, no API keys, no external server calls
- 4 Ukrainian voice models: 3 speakers from `ukrainian-tts-medium` + compact `lada` model
- Shows "Piper (local)" badge in voice selector, "edge-tts" for cloud voices
- Same speed slider works for both engines (rate converted to Piper's length_scale)
- Audio cached as WAV (Piper) or MP3 (edge-tts) by content hash
- Models must be downloaded once before first run (see Setup below)
- Returns 503 when models are missing (not 500)

### Knowledge Base
- Upload documents in many formats to build a personal library:
  - Plain text & Markdown: `.txt`, `.md`, `.markdown`, `.text`
  - eBooks: `.pdf`, `.epub`, `.fb2`, `.mobi`, `.azw3`
  - Office: `.docx`, `.odt`, `.rtf`, `.html`, `.htm`
- Binary formats are automatically converted to text in Python (PDF page extraction with encryption/robustness, EPUB chapter order, FB2 XML parsing, MOBI/AZW3 unpacking, DOCX via python-docx, ODT via odfpy, RTF/HTML via lxml)
- Click "Читати" to load any document into the editor and open the reader immediately
- Search documents by title and content
- Drag & drop file upload with a progress bar
- Auto-cleanup: documents not accessed for 30 days are removed
- SQLite storage (works locally, on Render, and on Vercel serverless — DB auto-falls back to a writable dir, `KB_DB_DIR` env takes priority)

### PWA (Progressive Web App)
- `manifest.json` + service worker cache the app shell for offline use
- Installable and launchable as a standalone app

### Supported Languages
23 languages: Ukrainian, Russian, Polish, English (US/UK), German, French, Spanish, Portuguese, Italian, Japanese, Chinese, Korean, Czech, Turkish, Arabic, Hindi, Hungarian, Romanian, Swedish, Norwegian, Finnish, Dutch.

### Theme Toggle
- Button in top-right corner (sun/moon icon) toggles between dark and light modes
- Dark mode: dark editor + dark reading screen with purple accents
- Light mode: light editor + warm cream reading screen
- Preference saved to localStorage

### Language Selector
- Quick language picker next to the theme toggle (top-right)
- Switches TTS language instantly
- Syncs with the language dropdown in the TTS bar

## Security

- **Static file isolation**: all public files in `static/` directory, source code not accessible via HTTP
- **XSS protection**: DOMPurify sanitizes rendered Markdown HTML
- **Voice validation**: only known voice names accepted by API
- **Text length limit**: max 10,000 characters per TTS request
- **MAX_CONTENT_LENGTH**: 2 MB max request size
- **Path traversal protection**: static file routes use `send_from_directory` with validated paths
- **Rate limiting**: flask-limiter (600 requests/minute — абзац з англійськими словами дає кілька запитів; 60/мини ламало читання) — на Flask та Vercel serverless
- **Same-origin only**: wildcard CORS removed, API is only reachable from the app's own origin
- **Temp file cleanup**: guaranteed via finally blocks
- **Error logging**: all errors logged server-side, generic messages returned to client

## Health Check

`GET /health` → `{"status": "ok"}` — for monitoring on Render/Vercel.

## Project Structure

```
ЧИТАЛКА/
├── app/                   # Flask application package
│   ├── __init__.py        # App factory (create_app)
│   ├── config.py          # Constants: voices, limits, paths
│   ├── database.py        # Knowledge Base — SQLite storage + auto-cleanup
│   ├── document_parser.py # PDF/EPUB/FB2/MOBI/AZW3 → text converters
│   ├── routes.py          # API routes + KB endpoints + health check + static serving
│   └── tts.py             # edge-tts + Piper wrapper + markdown stripping + caching
├── api/
│   └── index.py           # Vercel serverless entry (standalone)
├── static/
│   ├── index.html         # Frontend: editor + reader + TTS + KB panel
│   ├── manifest.json      # PWA manifest
│   ├── sw.js              # Service worker (offline app shell)
│   └── icon.svg           # PWA / favicon icon
├── piper_engine.py        # Piper TTS local engine (Ukrainian voices)
├── piper_voices/          # Downloaded .onnx models (gitignored)
├── screenshots/           # Screenshots used in this README
├── tts_cache/             # Cached audio files (gitignored)
├── knowledge_base.db      # KB SQLite database (gitignored)
├── tests/
│   └── test_app.py        # pytest tests (49 tests)
├── .github/
│   └── workflows/
│       └── ci.yml         # GitHub Actions CI (pytest on push/PR)
├── run.py                 # Local/Render entry point
├── requirements.txt       # Pinned Python dependencies
├── render.yaml            # Render config
├── vercel.json            # Vercel config — maxDuration: 60s
├── .gitignore
└── README.md
```

## Run Locally

```bash
pip install -r requirements.txt
python run.py
```

Open http://localhost:5000

With gunicorn:
```bash
gunicorn "run:app" --bind 0.0.0.0:5000
```

## Download Piper Voice Models (one time)

Piper voices require `.onnx` model files to be downloaded once:

```bash
python -m piper.download_voices uk_UA-ukrainian_tts-medium --download-dir ./piper_voices
python -m piper.download_voices uk_UA-lada-x_low --download-dir ./piper_voices
```

This creates `./piper_voices/` with `.onnx` + `.onnx.json` files.
On Render, set `PIPER_VOICES_DIR` env var to a persistent disk path.

**Recommended default voice**: `uk-UA-PolinaNeural` (edge-tts) — best quality for Ukrainian.
Piper `uk_UA-ukrainian_tts-medium` voices are a good free alternative.

## Tests

```bash
pip install pytest
pytest tests/ -v
```

## Deploy to Vercel

1. Push to GitHub
2. On Vercel: import repo, Framework: **Other**, no build command
3. After each push: **Redeploy → Skip Build Cache**

## Tech Stack

- **Backend**: Python 3.11+, Flask 3.1, edge-tts >=7.3.1, piper-tts >=1.4.2, flask-limiter 3.12
- **Document parsing**: pypdf (PDF), ebooklib + lxml (EPUB), lxml (FB2), mobi (MOBI/AZW3), python-docx (DOCX), odfpy (ODT), lxml (RTF/HTML)
- **Frontend**: Vanilla JS, marked.js 4.3, highlight.js 11.9, DOMPurify 3.1, PWA (manifest + service worker)
- **Fonts**: Inter (UI), JetBrains Mono (code), Merriweather (reading)
- **Hosting**: Vercel (serverless) or local Flask/gunicorn
- **Testing**: pytest, GitHub Actions CI
- **Database**: SQLite (Knowledge Base, auto-cleanup after 30 days)
