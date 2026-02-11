"""
Modal entry point — HTTP endpoints for thumbnail generation, YouTube curation, and lip sync.

Endpoints:
- POST /process_transcript  — thumbnail + title + description + tags from transcript
- GET  /get_thumbnail       — serve stored thumbnail by ID
- POST /sync_lips           — lip-synced video from video + audio URLs (async, chunked parallel GPU)
- GET  /get_job_status      — poll async lip sync job status
- GET  /get_synced_video    — serve stored lip-synced video by ID
"""

import modal

# ---------------------------------------------------------------------------
# Container image for thumbnail + curator (CPU-only)
# ---------------------------------------------------------------------------
image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install(
        "openai",
        "requests",
        "Pillow",
        "fastapi[standard]",
    )
    # Bundle all DOE layers into the container
    .add_local_dir("directives", remote_path="/root/app/directives")
    .add_local_dir("execution", remote_path="/root/app/execution")
    .add_local_dir("orchestration", remote_path="/root/app/orchestration")
    .add_local_dir("knowledge_base", remote_path="/root/app/knowledge_base")
    .add_local_file("config.py", remote_path="/root/app/config.py")
)

# ---------------------------------------------------------------------------
# Container image for MuseTalk lip sync (GPU)
# ---------------------------------------------------------------------------
musetalk_image = (
    modal.Image.debian_slim(python_version="3.10")
    .apt_install(
        "ffmpeg", "libsm6", "libxext6", "libxrender-dev", "libgomp1", "git",
        "libsndfile1",  # required by soundfile/librosa
    )
    .pip_install(
        "torch==2.1.0", "torchvision", "torchaudio",
        extra_options="--index-url https://download.pytorch.org/whl/cu118",
    )
    .pip_install(
        # MuseTalk core dependencies (from its requirements.txt)
        "numpy<2",  # MuseTalk's compiled deps require NumPy 1.x
        "diffusers==0.30.2",
        "accelerate==0.28.0",
        "opencv-python==4.9.0.80",
        "soundfile==0.12.1",
        "transformers==4.39.2",
        "huggingface_hub==0.30.2",
        "librosa==0.11.0",
        "einops==0.8.1",
        "omegaconf",
        "pyyaml",
        "ffmpeg-python",
        "moviepy",
        "gdown",
        "imageio[ffmpeg]",
        # face detection (MuseTalk uses face_alignment internally)
        "face-alignment",
        # openmim needed for mim install of mm-ecosystem
        "openmim",
        # API + infra
        "requests",
        "Pillow",
        "fastapi[standard]",
    )
    # Install mm-ecosystem via mim (handles CUDA-compatible builds)
    .run_commands(
        "mim install mmengine 'mmcv>=2.0.0rc4,<2.2.0' 'mmdet>=3.0.0,<3.3.0' mmpose",
    )
    # Clone MuseTalk repo (not pip-installable — used as a script library)
    .run_commands(
        "cd /opt && git clone https://github.com/TMElyralab/MuseTalk.git",
    )
    # Bundle DOE layers (execution + orchestration needed for step_wrapper/logging)
    .add_local_dir("directives", remote_path="/root/app/directives")
    .add_local_dir("execution", remote_path="/root/app/execution")
    .add_local_dir("orchestration", remote_path="/root/app/orchestration")
    .add_local_file("config.py", remote_path="/root/app/config.py")
)

# ---------------------------------------------------------------------------
def _get_modal_url(function_name: str) -> str:
    """Build a Modal endpoint URL, reading workspace name from env."""
    import os
    workspace = os.environ.get("MODAL_WORKSPACE", "")
    if not workspace:
        workspace = os.environ.get("MODAL_WORKSPACE_NAME", "UNKNOWN-WORKSPACE")
    app_name = "yt-thumbnail-curator"
    return f"https://{workspace}--{app_name}-{function_name}.modal.run"


# Modal app + storage resources
# ---------------------------------------------------------------------------
app = modal.App(name="yt-thumbnail-curator", image=image)
vol = modal.Volume.from_name("thumbnail-storage", create_if_missing=True)
lipsync_vol = modal.Volume.from_name("lipsync-storage", create_if_missing=True)
musetalk_models_nfs = modal.NetworkFileSystem.from_name(
    "musetalk-models", create_if_missing=True
)


@app.function(
    secrets=[modal.Secret.from_name("openrouter-api-key")],
    timeout=300,
    volumes={"/thumbnails": vol},
)
@modal.fastapi_endpoint(method="POST")
def process_transcript(request: dict):
    """
    Main endpoint — receives transcript from n8n, returns thumbnail URL + metadata.

    Expected request body:
    {
        "transcript": "the full video transcript text..."
    }

    Returns:
    {
        "thumbnail_url": "https://...",
        "title": "...",
        "description": "...",
        "tags": [...]
    }
    """
    import sys
    import uuid
    import base64
    import os

    sys.path.insert(0, "/root/app")

    from orchestration.orchestrator import run

    transcript = request.get("transcript", "")
    if not transcript:
        return {"error": "No transcript provided. Send {\"transcript\": \"your text here\"}"}

    result = run(transcript, base_dir="/root/app")

    # Save thumbnails to volume and replace base64 list with URLs
    if result.get("thumbnail_base64_list"):
        os.makedirs("/thumbnails", exist_ok=True)
        thumbnail_urls = []
        for thumb_b64 in result["thumbnail_base64_list"]:
            img_id = uuid.uuid4().hex[:12]
            img_path = f"/thumbnails/{img_id}.png"
            img_bytes = base64.b64decode(thumb_b64)
            with open(img_path, "wb") as f:
                f.write(img_bytes)
            thumbnail_urls.append(
                f"{_get_modal_url('get-thumbnail')}?id={img_id}"
            )
        vol.commit()
        result["thumbnail_urls"] = thumbnail_urls
        del result["thumbnail_base64_list"]

    # Remove internal fields from response
    result.pop("thumbnail_mime_type", None)
    result.pop("log_path", None)

    return result


@app.function(
    volumes={"/thumbnails": vol},
)
@modal.fastapi_endpoint(method="GET")
def get_thumbnail(id: str):
    """Serve a stored thumbnail image by ID."""
    from fastapi.responses import FileResponse, JSONResponse

    path = f"/thumbnails/{id}.png"
    import os
    if not os.path.exists(path):
        return JSONResponse({"error": "Thumbnail not found"}, status_code=404)

    return FileResponse(path, media_type="image/png")


# ---------------------------------------------------------------------------
# Lip Sync — Chunked Parallel Processing (GPU)
#
# Architecture:
#   POST /sync_lips (CPU) → splits video → _sync_one_chunk.map() (N × GPU)
#                         → stitches results → saves to volume
#   GET  /get_job_status  → poll async job status
#   GET  /get_synced_video → serve stored video
# ---------------------------------------------------------------------------

JOB_STATUS_DIR = "/lipsync_output/jobs"


def _download_file(url: str, dest_path: str):
    """Download a file from a URL to a local path."""
    import requests as req

    resp = req.get(url, stream=True, timeout=300)
    resp.raise_for_status()
    with open(dest_path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)


def _write_job_status(job_id: str, status: dict):
    """Write job status JSON to the lipsync volume."""
    import json
    import os

    os.makedirs(JOB_STATUS_DIR, exist_ok=True)
    status_path = f"{JOB_STATUS_DIR}/{job_id}.json"
    with open(status_path, "w") as f:
        json.dump(status, f)
    lipsync_vol.commit()


@app.function(
    image=musetalk_image,
    gpu="A10G",
    timeout=600,
    scaledown_window=60,
    network_file_systems={"/models": musetalk_models_nfs},
)
def sync_one_chunk(video_bytes: bytes, audio_bytes: bytes) -> bytes:
    """
    GPU worker — process a single video+audio chunk through MuseTalk.

    Accepts and returns raw bytes (Modal serializes args for .map()).
    """
    import sys
    import os
    import tempfile

    sys.path.insert(0, "/root/app")
    from execution.sync_lips import sync

    with tempfile.TemporaryDirectory() as tmpdir:
        video_path = os.path.join(tmpdir, "chunk_video.mp4")
        audio_path = os.path.join(tmpdir, "chunk_audio.wav")

        with open(video_path, "wb") as f:
            f.write(video_bytes)
        with open(audio_path, "wb") as f:
            f.write(audio_bytes)

        synced_path = sync(video_path, audio_path, "/models")

        with open(synced_path, "rb") as f:
            return f.read()


@app.function(
    image=musetalk_image,
    timeout=1800,
    volumes={"/lipsync_output": lipsync_vol},
    network_file_systems={"/models": musetalk_models_nfs},
)
def _run_lipsync_job(job_id: str, video_url: str, audio_url: str):
    """
    Background job — downloads media, splits into chunks, dispatches parallel
    GPU workers, stitches result, saves to volume.

    Runs on CPU (no gpu= specified). Only sync_one_chunk uses GPU.
    """
    import sys
    import os
    import time
    import shutil
    import tempfile

    sys.path.insert(0, "/root/app")
    from execution.sync_lips import (
        get_duration, calculate_chunks, split_video, stitch_chunks,
    )

    start_time = time.time()

    _write_job_status(job_id, {
        "status": "downloading",
        "started_at": start_time,
    })

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            # 1. Download video and audio
            video_path = os.path.join(tmpdir, "input_video.mp4")
            audio_path = os.path.join(tmpdir, "input_audio.wav")
            _download_file(video_url, video_path)
            _download_file(audio_url, audio_path)

            # 2. Determine chunk count
            duration = get_duration(video_path)
            num_chunks = calculate_chunks(duration)

            _write_job_status(job_id, {
                "status": "processing",
                "started_at": start_time,
                "duration_seconds": round(duration, 1),
                "num_chunks": num_chunks,
            })

            if num_chunks == 1:
                # Short video — process directly without splitting
                video_bytes_list = [open(video_path, "rb").read()]
                audio_bytes_list = [open(audio_path, "rb").read()]
            else:
                # 3. Split into chunks
                chunks_dir = os.path.join(tmpdir, "chunks")
                os.makedirs(chunks_dir)
                chunks = split_video(video_path, audio_path, num_chunks, chunks_dir)

                video_bytes_list = []
                audio_bytes_list = []
                for chunk in chunks:
                    with open(chunk["video"], "rb") as f:
                        video_bytes_list.append(f.read())
                    with open(chunk["audio"], "rb") as f:
                        audio_bytes_list.append(f.read())

            # 4. Dispatch parallel GPU workers
            synced_bytes_list = list(
                sync_one_chunk.map(video_bytes_list, audio_bytes_list)
            )

            # 5. Write synced chunks to disk and stitch
            output_path_final = os.path.join(tmpdir, "final_output.mp4")

            if num_chunks == 1:
                with open(output_path_final, "wb") as f:
                    f.write(synced_bytes_list[0])
            else:
                synced_dir = os.path.join(tmpdir, "synced_chunks")
                os.makedirs(synced_dir)
                synced_paths = []
                for i, synced_bytes in enumerate(synced_bytes_list):
                    path = os.path.join(synced_dir, f"synced_{i:03d}.mp4")
                    with open(path, "wb") as f:
                        f.write(synced_bytes)
                    synced_paths.append(path)

                stitch_chunks(synced_paths, output_path_final)

            # 6. Save to volume
            video_file = f"{job_id}.mp4"
            dest_path = f"/lipsync_output/{video_file}"
            os.makedirs("/lipsync_output", exist_ok=True)
            shutil.copy(output_path_final, dest_path)

        processing_time = time.time() - start_time

        _write_job_status(job_id, {
            "status": "completed",
            "started_at": start_time,
            "processing_time_seconds": round(processing_time, 2),
            "num_chunks": num_chunks,
            "duration_seconds": round(duration, 1),
            "synced_video_url": (
                f"{_get_modal_url('get-synced-video')}?id={job_id}"
            ),
        })

    except Exception as e:
        _write_job_status(job_id, {
            "status": "failed",
            "started_at": start_time,
            "processing_time_seconds": round(time.time() - start_time, 2),
            "error": str(e),
        })


@app.function(
    image=musetalk_image,
    timeout=60,
    volumes={"/lipsync_output": lipsync_vol},
)
@modal.fastapi_endpoint(method="POST")
def sync_lips(request: dict):
    """
    Lip sync endpoint — accepts video and audio URLs, kicks off async processing.

    Returns immediately with a job_id for polling via /get_job_status.

    Expected request body:
    {
        "video_url": "https://...",
        "audio_url": "https://..."
    }

    Returns:
    {
        "job_id": "abc123def456",
        "status": "accepted",
        "poll_url": "https://...get_job_status?id=abc123def456"
    }
    """
    import uuid

    video_url = request.get("video_url")
    audio_url = request.get("audio_url")

    if not video_url or not audio_url:
        return {"error": "Both video_url and audio_url are required", "status": "failed"}

    job_id = uuid.uuid4().hex[:12]

    # Write initial job status
    _write_job_status(job_id, {"status": "accepted"})

    # Spawn background processing job (returns immediately)
    _run_lipsync_job.spawn(job_id, video_url, audio_url)

    return {
        "job_id": job_id,
        "status": "accepted",
        "poll_url": (
            f"{_get_modal_url('get-job-status')}?id={job_id}"
        ),
    }


@app.function(
    volumes={"/lipsync_output": lipsync_vol},
)
@modal.fastapi_endpoint(method="GET")
def get_job_status(id: str):
    """Poll the status of an async lip sync job."""
    from fastapi.responses import JSONResponse
    import json
    import os

    lipsync_vol.reload()
    status_path = f"{JOB_STATUS_DIR}/{id}.json"

    if not os.path.exists(status_path):
        return JSONResponse({"error": "Job not found"}, status_code=404)

    with open(status_path, "r") as f:
        status = json.load(f)

    status["job_id"] = id
    return status


@app.function(
    volumes={"/lipsync_output": lipsync_vol},
)
@modal.fastapi_endpoint(method="GET")
def get_synced_video(id: str):
    """Serve a stored lip-synced video by ID."""
    from fastapi.responses import FileResponse, JSONResponse
    import os

    lipsync_vol.reload()
    path = f"/lipsync_output/{id}.mp4"
    if not os.path.exists(path):
        return JSONResponse({"error": "Video not found"}, status_code=404)

    return FileResponse(path, media_type="video/mp4")
