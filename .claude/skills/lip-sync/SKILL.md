# Lip Sync

Synchronizes lip movements in a video to match provided audio using MuseTalk (self-hosted GPU on Modal).

## Directive
See `directives/lipsync_agent.md` for the full SOP (goals, process, quality rules).

## Execution Scripts
- `execution/sync_lips.py` — MuseTalk: video + audio → lip-synced video

## Workflow (async, chunked parallel)
1. POST `/sync_lips` with video_url + audio_url → returns `job_id` immediately
2. Background job downloads media, splits into N chunks (based on duration)
3. Each chunk processed on separate A10G GPU via `sync_one_chunk.map()`
4. Synced chunks stitched back together with ffmpeg
5. Result saved to volume, job status updated to `completed`
6. Client polls `GET /get_job_status?id=` until done, then uses `synced_video_url`

## Model
MuseTalk (self-hosted GPU inference on Modal A10G, parallelized)

## Deployment
Separate Modal functions with dedicated GPU resources.
Does not interfere with existing thumbnail/curator pipeline.
25-min videos complete in ~3-5 min via 10 parallel GPU workers.
