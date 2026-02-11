# Thumbnail Generator

Generates a high-CTR YouTube thumbnail matching the channel's visual style from a video transcript.

## Directive
See `directives/thumbnail_agent.md` for the full SOP (goals, process, quality rules).

## Execution Scripts
All scripts live in `execution/`:
- `execution/analyze_thumbnails.py` — Gemini Vision: analyze knowledge base → style summary
- `execution/extract_concept.py` — Gemini: transcript → most clickable moment
- `execution/generate_thumbnail.py` — Gemini image gen: style + concept → base64 PNG

## Workflow
1. Analyze existing thumbnails in `knowledge_base/` for visual style
2. Extract the most compelling moment from the transcript
3. Generate a new thumbnail that matches the style and depicts the concept

## Model
All calls via OpenRouter → `google/gemini-2.5-flash`
