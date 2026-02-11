# Lip Sync Agent — Directive

## Goal
Synchronize lip movements in a video to match provided audio using MuseTalk, producing a natural-looking lip-synced video.

## Inputs
- Video file (MP4, MOV, or AVI) — provided as a URL
- Audio file (WAV, MP3, or M4A) — provided as a URL

## Outputs
- Lip-synced video file (MP4, returned as a download URL)

## Process

### Step 1: Accept & Queue (async)
POST `/sync_lips` returns a `job_id` immediately. Processing runs in background.
Client polls `GET /get_job_status?id=` until status is `completed` or `failed`.

### Step 2: Split Video into Chunks
For videos >60s, split into N parallel chunks using ffmpeg:
- ≤60s → 1 chunk (no split)
- 1-5 min → 3 chunks
- 5-15 min → 5 chunks
- 15+ min → 10 chunks

### Step 3: Parallel GPU Processing
Each chunk is dispatched to a separate A10G GPU container via `sync_one_chunk.map()`.
Each worker runs `execution/sync_lips.py` (MuseTalk inference) independently.

### Step 4: Stitch & Deliver
Synced chunks are concatenated back into a single video with ffmpeg.
Result is saved to the lipsync volume and a download URL is generated.

## Quality Rules
- Output video MUST have the same resolution and framerate as input
- Lip sync MUST be visibly aligned with audio (no drift)
- Face region MUST be stable (no jitter or artifacts)
- Audio quality MUST be preserved exactly
- Output MUST be a valid video file with an audio stream
- Output file MUST be at least 1MB (sanity check)

## Allowed Scripts
- `execution/sync_lips.py`

## Model
MuseTalk (self-hosted GPU inference on Modal)
