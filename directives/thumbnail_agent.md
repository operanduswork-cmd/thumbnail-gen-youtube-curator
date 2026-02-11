# Thumbnail Generation Agent — Directive

## Goal
Generate a high-CTR YouTube thumbnail that matches the channel's existing visual style, based on a video transcript.

## Inputs
- Video transcript (plain text)
- Existing channel thumbnails from `knowledge_base/` folder

## Outputs
- 3 generated thumbnail image variations (PNG, returned as base64 list)

## Process

### Step 1: Analyze Channel Style
Run `execution/analyze_thumbnails.py` with the path to `knowledge_base/`.
This sends all existing thumbnail images to OpenRouter → Gemini Vision and returns a style summary describing: dominant colors, text overlay style, face usage, layout patterns, branding elements, emotional tone.

### Step 2: Extract Thumbnail Concept
Run `execution/extract_concept.py` with the transcript.
This sends the transcript to OpenRouter → Gemini and identifies the single most clickable, emotional, or surprising moment. Returns a 1-2 sentence concept describing what the thumbnail should depict.

### Step 3: Generate 3 Thumbnail Variations
Run `execution/generate_thumbnail.py` 3 times with the style summary from Step 1 and the concept from Step 2.
Each call produces a different variation. Returns a list of 3 base64-encoded PNGs.

## Quality Rules
- Thumbnail MUST look visually consistent with existing channel thumbnails
- Text on thumbnail (if any) must be 5 words or fewer
- Image must be eye-catching at small sizes (mobile feed)
- No misleading or clickbait imagery that contradicts the transcript
- Aspect ratio: 16:9 (1280x720 preferred)
- Short transcripts (even a few sentences) are valid input — still extract a strong concept
- Thumbnails must NOT be squished or stretched — maintain natural 16:9 proportions
- Thumbnails should center on the founder's emotion — not generic or random, but intentional and professional

## Allowed Scripts
- `execution/analyze_thumbnails.py`
- `execution/extract_concept.py`
- `execution/generate_thumbnail.py`


## Model
All calls via OpenRouter → `google/gemini-2.5-flash`
