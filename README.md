# YouTube Thumbnail Generator & Curator

AI-powered YouTube thumbnail generation and video metadata (title, description, tags) creation. Deployed on [Modal](https://modal.com).

## Prerequisites

- Python 3.10+
- [Modal](https://modal.com) account + CLI
- API key for image generation (OpenRouter or Google Gemini)
- API key for LLM tasks (OpenRouter)
- 10-20 existing thumbnails from your YouTube channel
- 2-3 photos of the channel host/founder

## Quick Start

### 1. Clone the repo

```bash
git clone <repo-url>
cd thumbnail-gen-youtube-curator
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Install Modal CLI

```bash
pip install modal
modal setup
```

### 4. Run the setup wizard

```bash
python setup.py
```

This creates your `config.py` (channel details) and `.env` (API keys) interactively.

### 5. Add your thumbnails

- Drop **10-20** of your best-performing thumbnails into `knowledge_base/`
- Add **2-3** photos of the founder/host to `knowledge_base/founder/`
- (Optional) Sort language-specific thumbnails into `knowledge_base/thumbnails_en/` and `knowledge_base/thumbnails_de/`

### 6. Build your style profile

```bash
python execution/build_style_profile.py
```

This analyzes all your thumbnails and creates `knowledge_base/style_profile.json`.

### 7. Create Modal secret

```bash
modal secret create openrouter-api-key \
  IMAGE_API_BASE_URL=https://openrouter.ai/api/v1 \
  IMAGE_API_KEY=your-image-api-key \
  IMAGE_MODEL=google/gemini-2.5-flash-image \
  IMAGE_ANALYSIS_MODEL=google/gemini-2.5-flash \
  LLM_API_BASE_URL=https://openrouter.ai/api/v1 \
  LLM_API_KEY=your-llm-api-key \
  LLM_MODEL=anthropic/claude-sonnet-4 \
  MODAL_WORKSPACE=your-workspace-name
```

### 8. Deploy

```bash
modal deploy app.py
```

## Manual Setup (Alternative)

If you prefer not to use the setup wizard:

1. Copy `config.template.py` to `config.py` and fill in your channel details
2. Copy `.env.example` to `.env` and add your API keys
3. Follow steps 5-8 above

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/process_transcript` | POST | Send a transcript, get back thumbnail URLs + title + description + tags |
| `/get_thumbnail?id=` | GET | Serve a stored thumbnail by ID |

### Request Example

```bash
curl -X POST https://YOUR-WORKSPACE--yt-thumbnail-curator-process-transcript.modal.run \
  -H "Content-Type: application/json" \
  -d '{"transcript": "your full video transcript here..."}'
```

### Response Example

```json
{
  "thumbnail_urls": [
    "https://YOUR-WORKSPACE--yt-thumbnail-curator-get-thumbnail.modal.run?id=abc123",
    "https://YOUR-WORKSPACE--yt-thumbnail-curator-get-thumbnail.modal.run?id=def456",
    "https://YOUR-WORKSPACE--yt-thumbnail-curator-get-thumbnail.modal.run?id=ghi789"
  ],
  "title": "The ONLY AI Strategy That Actually Works in 2025",
  "description": "In this video...",
  "tags": ["AI strategy", "automation", "..."]
}
```

## Supported API Providers

| Task | Recommended | Alternatives |
|------|-------------|-------------|
| Image generation | OpenRouter -> Gemini | Google Gemini API directly |
| Image analysis | OpenRouter -> Gemini | Google Gemini API directly |
| LLM (title/desc) | OpenRouter -> Claude | Any OpenAI-compatible provider |

## Architecture

This project uses the **D-O-E** (Directive-Orchestration-Execution) framework:

- **Directives** (`directives/`) — Markdown SOPs defining goals and quality rules
- **Orchestration** (`orchestration/`) — Reads directives, routes to execution scripts
- **Execution** (`execution/`) — Deterministic Python scripts, no reasoning, just input -> output

See `CLAUDE.md` for full architecture docs.

## Local Testing

```bash
# Load env vars for local testing (Windows)
# Set IMAGE_API_KEY, LLM_API_KEY, etc. as environment variables

# Or on Linux/Mac:
export $(cat .env | xargs)

python _test.py
```
