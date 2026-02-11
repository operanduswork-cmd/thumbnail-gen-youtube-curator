"""
MuseTalk lip sync execution script.

Input: video path, audio path, models directory
Output: path to lip-synced video file

Supports chunked parallel processing for long videos:
- get_duration() → probe video length
- calculate_chunks() → decide how many parallel workers
- split_video() → ffmpeg split into N segments
- stitch_chunks() → ffmpeg concat synced segments
- sync() → process a single video+audio pair (used per-chunk)
"""

import json
import os
import sys
import subprocess
import tempfile
import shutil


MUSETALK_DIR = "/opt/MuseTalk"
MODELS_MARKER = ".models_ready"


# ---------------------------------------------------------------------------
# Chunked parallel processing helpers
# ---------------------------------------------------------------------------

def get_duration(file_path: str) -> float:
    """Get duration of a video or audio file in seconds via ffprobe."""
    result = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            file_path,
        ],
        capture_output=True, text=True, check=True,
    )
    return float(result.stdout.strip())


def calculate_chunks(duration_seconds: float) -> int:
    """Determine optimal number of parallel chunks based on video length."""
    if duration_seconds <= 60:
        return 1
    elif duration_seconds <= 300:
        return 3
    elif duration_seconds <= 900:
        return 5
    else:
        return 10


def split_video(video_path: str, audio_path: str, num_chunks: int, output_dir: str) -> list:
    """
    Split video and audio into equal-length chunks for parallel processing.

    Returns list of dicts: [{"video": path, "audio": path, "index": int}, ...]
    """
    duration = get_duration(video_path)
    chunk_duration = duration / num_chunks
    chunks = []

    for i in range(num_chunks):
        start = i * chunk_duration
        chunk_video = os.path.join(output_dir, f"chunk_{i:03d}_video.mp4")
        chunk_audio = os.path.join(output_dir, f"chunk_{i:03d}_audio.wav")

        # Split video — use -ss before -i for fast seeking, re-encode for exact cuts
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-ss", str(start),
                "-i", video_path,
                "-t", str(chunk_duration),
                "-c:v", "libx264", "-preset", "ultrafast",
                "-an",  # strip audio (we split audio separately)
                chunk_video,
            ],
            check=True, capture_output=True,
        )

        # Split audio
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-ss", str(start),
                "-i", audio_path,
                "-t", str(chunk_duration),
                "-c:a", "pcm_s16le",
                chunk_audio,
            ],
            check=True, capture_output=True,
        )

        chunks.append({"video": chunk_video, "audio": chunk_audio, "index": i})

    return chunks


def stitch_chunks(synced_chunk_paths: list, output_path: str) -> str:
    """
    Concatenate synced video chunks back into a single video.

    Args:
        synced_chunk_paths: List of paths to synced chunk MP4s, in order.
        output_path: Path for the final stitched output.

    Returns:
        Path to the stitched output video.
    """
    # Create ffmpeg concat list file
    concat_dir = os.path.dirname(output_path)
    concat_list = os.path.join(concat_dir, "concat_list.txt")
    with open(concat_list, "w") as f:
        for path in synced_chunk_paths:
            # ffmpeg concat requires escaped single quotes in paths
            safe_path = path.replace("'", "'\\''")
            f.write(f"file '{safe_path}'\n")

    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", concat_list,
            "-c:v", "libx264", "-preset", "medium",
            "-c:a", "aac",
            output_path,
        ],
        check=True, capture_output=True,
    )

    return output_path


def _ensure_models(models_dir: str):
    """Download MuseTalk model weights if not already cached."""
    marker = os.path.join(models_dir, MODELS_MARKER)
    if os.path.exists(marker):
        return

    os.makedirs(models_dir, exist_ok=True)

    # Download pretrained weights via huggingface_hub Python API
    from huggingface_hub import snapshot_download

    snapshot_download(
        "TMElyralab/MuseTalk",
        local_dir=os.path.join(models_dir, "musetalk"),
    )

    # Mark models as ready
    with open(marker, "w") as f:
        f.write("ready")


def _detect_face(video_path: str) -> bool:
    """Quick check that the video contains a detectable face in the first frame."""
    try:
        import cv2
        cap = cv2.VideoCapture(video_path)
        ret, frame = cap.read()
        cap.release()
        if not ret:
            return False

        # Use OpenCV's built-in face detector as a quick sanity check
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        face_cascade = cv2.CascadeClassifier(cascade_path)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(gray, 1.1, 4)
        return len(faces) > 0
    except Exception:
        # If detection fails, let MuseTalk handle it (it has its own detector)
        return True


def sync(video_path: str, audio_path: str, models_dir: str, lessons: str = "") -> str:
    """
    Run MuseTalk lip sync on video with audio.

    Args:
        video_path: Local path to input video file
        audio_path: Local path to input audio file
        models_dir: Path to cached MuseTalk model weights
        lessons: Self-annealing feedback (optional, unused by MuseTalk but
                 kept for step_wrapper compatibility)

    Returns:
        Local path to output synced video file (MP4)

    Raises:
        RuntimeError: If no face detected, MuseTalk fails, or output is invalid
    """
    # Validate inputs exist
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Video file not found: {video_path}")
    if not os.path.exists(audio_path):
        raise FileNotFoundError(f"Audio file not found: {audio_path}")

    # Quick face detection sanity check
    if not _detect_face(video_path):
        raise RuntimeError(
            "No face detected in the first frame of the video. "
            "MuseTalk requires a clearly visible face."
        )

    # Ensure models are downloaded
    _ensure_models(models_dir)

    # Create output directory and config
    output_dir = tempfile.mkdtemp(prefix="musetalk_out_")
    output_path = os.path.join(output_dir, "synced_output.mp4")

    # MuseTalk uses a YAML config for inference — create one dynamically
    import yaml

    inference_config = {
        "task_0": {
            "video_path": video_path,
            "audio_path": audio_path,
        }
    }
    config_path = os.path.join(output_dir, "inference_config.yaml")
    with open(config_path, "w") as f:
        yaml.dump(inference_config, f)

    # Determine model paths based on what was downloaded
    musetalk_model_dir = os.path.join(models_dir, "musetalk")
    # Check for v1.5 first, fallback to v1.0
    if os.path.exists(os.path.join(musetalk_model_dir, "musetalkV15")):
        unet_model = os.path.join(musetalk_model_dir, "musetalkV15", "pytorch_model.bin")
        unet_config = os.path.join(musetalk_model_dir, "musetalkV15", "musetalk.json")
        version = "v15"
    else:
        unet_model = os.path.join(musetalk_model_dir, "musetalk", "pytorch_model.bin")
        unet_config = os.path.join(musetalk_model_dir, "musetalk", "musetalk.json")
        version = "v1"

    # Run MuseTalk inference via scripts.inference module
    env = os.environ.copy()
    env["PYTHONPATH"] = MUSETALK_DIR + os.pathsep + env.get("PYTHONPATH", "")

    cmd = [
        sys.executable,
        "-m", "scripts.inference",
        "--inference_config", config_path,
        "--result_dir", output_dir,
        "--unet_model_path", unet_model,
        "--unet_config", unet_config,
        "--version", version,
    ]

    try:
        result = subprocess.run(
            cmd,
            cwd=MUSETALK_DIR,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=600,  # 10 minute timeout
        )
    except subprocess.TimeoutExpired:
        shutil.rmtree(output_dir, ignore_errors=True)
        raise RuntimeError("MuseTalk inference timed out after 10 minutes")
    except subprocess.CalledProcessError as e:
        shutil.rmtree(output_dir, ignore_errors=True)
        raise RuntimeError(f"MuseTalk inference failed: {e.stderr[:2000]}")

    # MuseTalk outputs to result_dir — find the output video
    # It typically creates a file like task_0/output.mp4 or similar
    import glob
    output_candidates = glob.glob(os.path.join(output_dir, "**", "*.mp4"), recursive=True)
    if not output_candidates:
        shutil.rmtree(output_dir, ignore_errors=True)
        raise RuntimeError("MuseTalk completed but no output MP4 found in result dir")

    # Use the first (or only) MP4 output
    actual_output = output_candidates[0]
    if actual_output != output_path:
        shutil.copy(actual_output, output_path)

    # Verify output exists
    if not os.path.exists(output_path):
        shutil.rmtree(output_dir, ignore_errors=True)
        raise RuntimeError("MuseTalk completed but no output file was produced")

    # Verify output has audio — if MuseTalk strips it, merge back
    probe_cmd = [
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=codec_type", "-of", "csv=p=0",
        output_path,
    ]
    probe_result = subprocess.run(probe_cmd, capture_output=True, text=True)

    if "audio" not in probe_result.stdout.lower():
        # MuseTalk output has no audio — merge the input audio back in
        merged_path = os.path.join(output_dir, "synced_with_audio.mp4")
        merge_cmd = [
            "ffmpeg", "-y",
            "-i", output_path,
            "-i", audio_path,
            "-c:v", "copy",
            "-c:a", "aac",
            "-shortest",
            merged_path,
        ]
        subprocess.run(merge_cmd, check=True, capture_output=True)

        if os.path.exists(merged_path):
            os.replace(merged_path, output_path)

    return output_path
