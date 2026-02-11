"""
Post-generation quality validators for each execution step.

Each checker returns a dict with:
  - overall_passed (bool)
  - issues (list of strings describing failures)
  - individual check results
"""

import base64
import os
import re
import subprocess


def check_title_quality(title: str, transcript: str = "") -> dict:
    """Validate title meets quality rules (language-agnostic)."""
    issues = []

    length_ok = len(title) < 70
    if not length_ok:
        issues.append(f"Title is {len(title)} chars, must be under 70")

    # Check if title is too short/vague (language-agnostic)
    is_specific = len(title.strip()) > 15
    if not is_specific:
        issues.append("Title is too short or vague — lacks specific content")

    # Check for CTR patterns (language-agnostic: numbers, punctuation, ellipsis)
    has_pattern = bool(
        re.search(r"\d", title)  # has a number
        or re.search(r"\.\.\.", title)  # curiosity gap
        or re.search(r"[!?]", title)  # punctuation energy
    )
    if not has_pattern:
        issues.append("Title lacks proven CTR pattern (numbers, curiosity gap, punctuation)")

    return {
        "overall_passed": length_ok and is_specific,
        "title_length": len(title),
        "title_length_ok": length_ok,
        "is_specific": is_specific,
        "has_ctr_pattern": has_pattern,
        "issues": issues,
    }


def check_description_quality(description: str, tags: list) -> dict:
    """Validate description and tags quality."""
    issues = []

    # Check for hook in first 2 lines
    lines = description.strip().split("\n")
    first_lines = " ".join(lines[:2]).strip()
    has_hook = len(first_lines) > 20  # At least some substance in the opening
    if not has_hook:
        issues.append("Description lacks a compelling opening hook")

    # Check for structure (bullet points or sections)
    has_structure = bool(
        re.search(r"[•\-\*]", description)  # bullet points
        or re.search(r"\d+[\.\)]", description)  # numbered list
    )
    if not has_structure:
        issues.append("Description lacks bullet points or structured sections")

    # Check tags
    tags_count = len(tags) if tags else 0
    tags_count_ok = 10 <= tags_count <= 15
    if not tags_count_ok:
        issues.append(f"Tags count is {tags_count}, should be 10-15")

    has_duplicates = tags and len(tags) != len(set(t.lower() for t in tags))
    if has_duplicates:
        issues.append("Tags contain duplicates")

    return {
        "overall_passed": has_hook and tags_count_ok and not has_duplicates,
        "has_hook": has_hook,
        "has_structure": has_structure,
        "tags_count": tags_count,
        "tags_count_ok": tags_count_ok,
        "has_duplicates": has_duplicates,
        "issues": issues,
    }


def check_thumbnail_quality(thumbnail_base64: str) -> dict:
    """Validate thumbnail image data."""
    issues = []

    # Check valid base64
    is_valid_base64 = False
    decoded_size = 0
    try:
        decoded = base64.b64decode(thumbnail_base64)
        is_valid_base64 = True
        decoded_size = len(decoded)
    except Exception:
        issues.append("Invalid base64 encoding")

    # Check file size (50KB - 5MB)
    size_ok = False
    if is_valid_base64:
        size_kb = decoded_size / 1024
        size_ok = 50 < size_kb < 5120
        if not size_ok:
            issues.append(f"Image size {size_kb:.0f}KB outside expected range (50KB-5MB)")

    # Check if it's actually an image (PNG/JPEG header)
    is_image = False
    if is_valid_base64 and decoded_size > 8:
        # PNG starts with \x89PNG, JPEG with \xff\xd8\xff
        if decoded[:4] == b"\x89PNG" or decoded[:3] == b"\xff\xd8\xff":
            is_image = True
        else:
            issues.append("Data does not have PNG or JPEG header")

    return {
        "overall_passed": is_valid_base64 and is_image and size_ok,
        "is_valid_base64": is_valid_base64,
        "is_image": is_image,
        "size_bytes": decoded_size,
        "size_appropriate": size_ok,
        "issues": issues,
    }


def check_concept_quality(concept_result: dict) -> dict:
    """Validate thumbnail concept dict with 'concept' and 'lang' keys."""
    issues = []

    # Validate structure
    has_concept = isinstance(concept_result, dict) and "concept" in concept_result
    has_lang = isinstance(concept_result, dict) and "lang" in concept_result
    if not has_concept:
        issues.append("Missing 'concept' key in result")
        return {"overall_passed": False, "issues": issues}
    if not has_lang:
        issues.append("Missing 'lang' key in result")

    concept = concept_result.get("concept", "")
    lang = concept_result.get("lang", "")

    # Check concept length (5-80 words target, allow some flexibility)
    word_count = len(concept.strip().split())
    appropriate_length = 3 <= word_count <= 30
    if not appropriate_length:
        issues.append(f"Concept is {word_count} words, expected 3-30")

    # Check lang is valid
    valid_lang = lang in ("en", "de")
    if not valid_lang:
        issues.append(f"Invalid lang '{lang}', expected 'en' or 'de'")

    return {
        "overall_passed": has_concept and appropriate_length and valid_lang,
        "concept_word_count": word_count,
        "appropriate_length": appropriate_length,
        "lang": lang,
        "valid_lang": valid_lang,
        "issues": issues,
    }


def check_lipsync_quality(synced_video_path: str) -> dict:
    """Validate lip-synced video output."""
    issues = []

    # Check file exists
    if not os.path.exists(synced_video_path):
        return {
            "overall_passed": False,
            "issues": ["Output video file not found"],
        }

    # Check file size (should be >1MB for any real video)
    file_size = os.path.getsize(synced_video_path)
    size_ok = file_size > 1_000_000
    if not size_ok:
        issues.append(f"Output video suspiciously small: {file_size} bytes")

    # Check video is valid and has duration
    duration_ok = False
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                synced_video_path,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        duration = float(result.stdout.strip())
        duration_ok = duration > 0.1
        if not duration_ok:
            issues.append(f"Video duration invalid: {duration}s")
    except Exception as e:
        issues.append(f"Could not probe video duration: {e}")

    # Check video has audio stream
    has_audio = False
    try:
        result = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-select_streams", "a:0",
                "-show_entries", "stream=codec_type",
                "-of", "csv=p=0",
                synced_video_path,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        has_audio = "audio" in result.stdout.lower()
        if not has_audio:
            issues.append("Output video missing audio stream")
    except Exception:
        issues.append("Could not detect audio stream")

    return {
        "overall_passed": size_ok and duration_ok and has_audio,
        "file_size_bytes": file_size,
        "size_appropriate": size_ok,
        "valid_duration": duration_ok,
        "has_audio_stream": has_audio,
        "issues": issues,
    }


