# YouTube Curator Agent — Directive

## Goal
Generate a CTR-optimized YouTube title, SEO-rich description, and relevant tags from a video transcript.

## Inputs
- Video transcript (plain text)
- Channel info from `config.py` (name, niche, audience, socials)

## Outputs
- `title`: A single YouTube title string (max 70 characters)
- `description`: A YouTube description (500-1500 characters)
- `tags`: A list of 10-15 relevant tags

## Process

### Step 1: Generate Title
Run `execution/generate_title.py` with the transcript.
This sends the transcript to OpenRouter → Claude and generates a CTR-driven title using one of these patterns:
- Curiosity gap: "I Tried X for 30 Days... Here's What Happened"
- Bold claim: "The ONLY Way to X in 2025"
- Number + benefit: "7 Mistakes That Are Killing Your X"
- Direct value: "How to X Without Y"

### Step 2: Generate Description and Tags
Run `execution/generate_description.py` with the transcript, the title from Step 1, and channel info from config.
This sends everything to OpenRouter → Claude and returns a JSON object with `description` and `tags`.

The description includes:
- Hook sentence (first 2 lines visible before "Show More")
- Summary of video content
- Timestamps placeholder
- Channel info and social links from config
- Call to action (subscribe, like, comment)

Tags are a mix of:
- Broad topic tags
- Specific long-tail tags
- Channel/brand tags

## Quality Rules
- Title must be under 70 characters
- Title must NOT be generic — it must reference specific content from the transcript
- Description first 2 lines must hook the viewer (visible in search results)
- Tags must be relevant — no spam tags
- All text must be in the same language as the transcript

## Allowed Scripts
- `execution/generate_title.py`
- `execution/generate_description.py`

## Model
All calls via OpenRouter → `anthropic/claude-sonnet-4`
