# YouTube Curator

Generates a CTR-optimized YouTube title, SEO-rich description, and relevant tags from a video transcript.

## Directive
See `directives/curator_agent.md` for the full SOP (goals, process, quality rules).

## Execution Scripts
All scripts live in `execution/`:
- `execution/generate_title.py` — Claude: transcript → CTR title (max 70 chars)
- `execution/generate_description.py` — Claude: transcript + title + config → description + tags

## Workflow
1. Generate a CTR-driven title from the transcript
2. Generate a description with tags using the title and channel info

## Model
All calls via OpenRouter → `anthropic/claude-sonnet-4`
