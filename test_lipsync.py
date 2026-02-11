"""
Quick test script — sends local video+audio bytes directly to the
sync_one_chunk GPU worker on Modal. Bypasses URL download step.

Usage: python test_lipsync.py
"""

import modal
import time
import sys

sync_fn = modal.Function.from_name("yt-thumbnail-curator", "sync_one_chunk")

VIDEO_PATH = r"C:\Users\Abhinav Mukala\Downloads\data.mp4"
AUDIO_PATH = r"C:\Users\Abhinav Mukala\Downloads\data_audio.wav"

# For a quick test, only send the first 30 seconds (trim locally)
# Full 12-min video would take too long for a single-chunk test
import subprocess
import tempfile
import os

tmpdir = tempfile.mkdtemp()
short_video = os.path.join(tmpdir, "short_video.mp4")
short_audio = os.path.join(tmpdir, "short_audio.wav")

print("Trimming first 30 seconds for quick test...")
subprocess.run([
    "ffmpeg", "-y", "-ss", "0", "-i", VIDEO_PATH,
    "-t", "30", "-c:v", "libx264", "-preset", "ultrafast", "-an",
    short_video,
], check=True, capture_output=True)

subprocess.run([
    "ffmpeg", "-y", "-ss", "0", "-i", AUDIO_PATH,
    "-t", "30", "-c:a", "pcm_s16le",
    short_audio,
], check=True, capture_output=True)

print(f"Video chunk: {os.path.getsize(short_video) / 1024:.0f} KB")
print(f"Audio chunk: {os.path.getsize(short_audio) / 1024:.0f} KB")

with open(short_video, "rb") as f:
    video_bytes = f.read()
with open(short_audio, "rb") as f:
    audio_bytes = f.read()

print(f"\nSending to Modal GPU worker (sync_one_chunk)...")
print(f"This is the first run — model weights (~5GB) will download first.")
print(f"Subsequent runs will be much faster.\n")

start = time.time()

try:
    result_bytes = sync_fn.remote(video_bytes, audio_bytes)
    elapsed = time.time() - start

    output_path = os.path.join(tmpdir, "synced_output.mp4")
    with open(output_path, "wb") as f:
        f.write(result_bytes)

    print(f"SUCCESS!")
    print(f"  Processing time: {elapsed:.1f}s")
    print(f"  Output size: {len(result_bytes) / 1024:.0f} KB")
    print(f"  Saved to: {output_path}")

    # Copy to Downloads for easy access
    final = r"C:\Users\Abhinav Mukala\Downloads\synced_test_output.mp4"
    import shutil
    shutil.copy(output_path, final)
    print(f"  Also saved to: {final}")

except Exception as e:
    elapsed = time.time() - start
    print(f"FAILED after {elapsed:.1f}s")
    print(f"  Error: {e}")
    sys.exit(1)
