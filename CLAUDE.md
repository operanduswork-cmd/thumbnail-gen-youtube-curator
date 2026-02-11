# Thumbnail Generator & YouTube Curator

## Architecture: D-O-E (Directive-Orchestration-Execution)

This project uses the DOE framework with explicit layer separation:

- **Directives** = `directives/` folder — markdown SOPs defining goals, process, quality rules
- **Orchestration** = `orchestration/orchestrator.py` — reads directives, routes to execution scripts
- **Execution** = `execution/` folder — deterministic Python scripts, no reasoning, just input→output

Skills in `.claude/skills/` provide Claude Code shortcuts that reference the DOE layers.

## DOE Layers

### Directives (`directives/`)
- `thumbnail_agent.md` — SOP for thumbnail generation workflow
- `curator_agent.md` — SOP for YouTube title/description/tags workflow
- `lipsync_agent.md` — SOP for lip sync workflow

### Execution (`execution/`)
- `analyze_thumbnails.py` — OpenRouter→Gemini Vision: analyze knowledge base → style summary
- `extract_concept.py` — OpenRouter→Gemini: transcript → most clickable moment
- `generate_thumbnail.py` — OpenRouter→Gemini: style + concept → base64 PNG (called 3x for 3 variations)

- `generate_title.py` — OpenRouter→Claude: transcript → CTR title
- `generate_description.py` — OpenRouter→Claude: transcript + title → description + tags
- `sync_lips.py` — MuseTalk (self-hosted GPU): video + audio → lip-synced video

### Orchestration (`orchestration/`)
- `orchestrator.py` — reads directive files, calls execution scripts in sequence

## Skills

### /thumbnail-generator
Generates 3 high-CTR YouTube thumbnail variations matching the channel's visual style.
Uses `directives/thumbnail_agent.md` + execution scripts via OpenRouter → Gemini.

### /youtube-curator
Generates CTR-optimized YouTube title, description, and tags.
Uses `directives/curator_agent.md` + execution scripts via OpenRouter → Claude.

### /lip-sync
Synchronizes lip movements in a video to match provided audio.
Uses `directives/lipsync_agent.md` + `execution/sync_lips.py` via MuseTalk on GPU.

## API Routing

- Thumbnail tasks → IMAGE_MODEL (default: `google/gemini-2.5-flash`) via IMAGE_API_BASE_URL
- Curator tasks → LLM_MODEL (default: `anthropic/claude-sonnet-4`) via LLM_API_BASE_URL
- Lip sync tasks → MuseTalk (self-hosted GPU on Modal, no external API)

API keys and model names are configured via `.env` (local) and Modal secret `openrouter-api-key` (deployed).

## Deployment

Hosted on Modal.com with separate CPU and GPU functions:

### CPU Endpoints (thumbnail + curator)
- `POST /process_transcript` — transcript → thumbnail_urls, title, description, tags
- `GET /get_thumbnail?id=` — serve stored thumbnail

### GPU Endpoints (lip sync — async, chunked parallel)
- `POST /sync_lips` — video_url + audio_url → job_id (async, returns immediately)
- `GET /get_job_status?id=` — poll job status (accepted → downloading → processing → completed/failed)
- `GET /get_synced_video?id=` — serve stored lip-synced video

Lip sync uses chunked parallel processing: long videos are split into segments, each processed
on a separate A10G GPU via `sync_one_chunk.map()`, then stitched back together.
A 25-min video splits into 10 chunks and completes in ~3-5 min instead of ~45 min.

## New User Setup (Students)

If you just cloned this repo, follow these steps to set it up for your own YouTube channel.

### Prerequisites
- Python 3.10+
- Modal account (https://modal.com) — free tier works
- API key from OpenRouter (https://openrouter.ai) or Google Gemini
- 10-20 existing thumbnails from your channel
- 2-3 photos of the channel host/founder

### Step-by-step setup

1. **Install dependencies**: `pip install -r requirements.txt`
2. **Install Modal CLI**: `pip install modal && modal setup`
3. **Run the setup wizard**: `python setup.py`
   - This asks for your channel details and API keys
   - Generates `config.py` and `.env`
4. **Add your thumbnails**:
   - Drop 10-20 thumbnails into `knowledge_base/`
   - Drop 2-3 founder photos into `knowledge_base/founder/`
5. **Build style profile**: `python execution/build_style_profile.py`
6. **Create Modal secret** (copy the exact command printed by setup.py at the end)
7. **Deploy**: `modal deploy app.py`
8. **Test**: POST to your `/process_transcript` endpoint with `{"transcript": "your text"}`

### How to check if already set up
- `config.py` exists → channel config done
- `.env` exists → API keys configured
- `knowledge_base/style_profile.json` exists → style profile built
- Images in `knowledge_base/` → thumbnails added

### Troubleshooting
- 401 errors → check API key in `.env`
- "text instead of image" → IMAGE_MODEL doesn't support image generation
- Modal deploy fails → run `modal setup` first
- Missing module errors → run `pip install -r requirements.txt`

### IMPORTANT: When a user asks for help setting up, walk them through steps 1-8 above. Run setup.py in the terminal for them. After setup.py completes, remind them to add thumbnails to knowledge_base/ and founder photos to knowledge_base/founder/, then run build_style_profile.py.

## Key Files

- `config.py` — channel info (name, founder, socials, CTA) — generated by setup.py
- `config.template.py` — template for config.py with placeholders
- `.env` — API keys and model config — generated by setup.py
- `knowledge_base/` — drop existing channel thumbnails here (PNG/JPG)
- `app.py` — Modal entry point (CPU + GPU endpoints)
- `orchestration/orchestrator.py` — the brain that reads directives and routes work
- `setup.py` — interactive setup wizard for new users
