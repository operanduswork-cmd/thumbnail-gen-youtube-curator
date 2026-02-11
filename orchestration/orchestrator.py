"""
D-O-E Orchestrator — reads directive markdown files and routes work to execution scripts.

This is the "brain" that connects Directives to Execution.
It reads directives/*.md to understand what to do, then calls execution/*.py scripts.
Integrates logging, quality checks, and self-annealing for continuous improvement.
"""

import os
import importlib.util

from execution.logger import RunLogger
from execution.annealing import AnnealingManager
from execution.step_wrapper import execute_step
from execution.quality_checks import (
    check_concept_quality,
    check_thumbnail_quality,
    check_title_quality,
    check_description_quality,
    check_lipsync_quality,
)


# Base paths — set at module level, overridden in run() for Modal compatibility
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIRECTIVES_DIR = os.path.join(BASE_DIR, "directives")
EXECUTION_DIR = os.path.join(BASE_DIR, "execution")
KNOWLEDGE_BASE_DIR = os.path.join(BASE_DIR, "knowledge_base")


def load_directive(filename: str) -> dict:
    """
    Read a directive markdown file and parse it into sections.

    Returns a dict like:
    {
        "title": "Thumbnail Generation Agent — Directive",
        "Goal": "Generate a high-CTR...",
        "Process": "Step 1: ...",
        "Quality Rules": "- Must match...",
        "Allowed Scripts": "- execution/analyze_thumbnails.py\n- ...",
        ...
    }
    """
    directive_path = os.path.join(DIRECTIVES_DIR, filename)
    with open(directive_path, "r", encoding="utf-8") as f:
        content = f.read()

    sections = {}
    current_section = "title"
    current_lines = []

    for line in content.split("\n"):
        if line.startswith("## "):
            sections[current_section] = "\n".join(current_lines).strip()
            current_section = line[3:].strip()
            current_lines = []
        elif line.startswith("# ") and current_section == "title":
            current_lines.append(line[2:].strip())
        else:
            current_lines.append(line)

    sections[current_section] = "\n".join(current_lines).strip()
    return sections


def load_script(script_name: str):
    """Dynamically import an execution script from the execution/ folder."""
    script_path = os.path.join(EXECUTION_DIR, script_name)
    spec = importlib.util.spec_from_file_location(
        script_name.replace(".py", ""), script_path
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_thumbnail_flow(transcript: str, logger: RunLogger, annealing_mgr: AnnealingManager) -> dict:
    """
    Execute the thumbnail generation workflow:
    1. Extract concept + detect language from transcript
    2. Generate 3 thumbnail variations using language-matched style references
    3. Enhance each thumbnail with Pillow (sharpen, contrast, upscale)
    """
    # Load the directive (reserved for future directive-driven routing)
    load_directive("thumbnail_agent.md")

    # Step 1: Extract concept + detect language
    extract_mod = load_script("extract_concept.py")
    concept_result, _ = execute_step(
        step_name="extract_concept",
        step_function=extract_mod.extract,
        step_args={"transcript": transcript},
        logger=logger,
        annealing_mgr=annealing_mgr,
        quality_checker=lambda result: check_concept_quality(result),
    )

    concept = concept_result["concept"]
    lang = concept_result["lang"]

    # Load config for founder appearance
    config_path = os.path.join(BASE_DIR, "config.py")
    spec = importlib.util.spec_from_file_location("config", config_path)
    config_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config_mod)
    founder_appearance = config_mod.CHANNEL_CONFIG.get("founder_appearance", "")

    # Step 2: Generate 3 thumbnail variations
    generate_mod = load_script("generate_thumbnail.py")
    thumbnail_base64_list = []

    for i in range(3):
        thumbnail_base64, _ = execute_step(
            step_name=f"generate_thumbnail_{i+1}",
            step_function=generate_mod.generate,
            step_args={
                "thumbnail_concept": concept,
                "lang": lang,
                "knowledge_base_path": KNOWLEDGE_BASE_DIR,
                "founder_appearance": founder_appearance,
            },
            logger=logger,
            annealing_mgr=annealing_mgr,
            quality_checker=lambda result: check_thumbnail_quality(result),
            max_retries=2,
        )

        thumbnail_base64_list.append(thumbnail_base64)

    return {
        "thumbnail_base64_list": thumbnail_base64_list,
        "thumbnail_mime_type": "image/png",
        "concept": concept,
        "lang": lang,
    }


def run_curator_flow(transcript: str, logger: RunLogger, annealing_mgr: AnnealingManager) -> dict:
    """
    Execute the YouTube curator workflow:
    1. Generate title → CTR-optimized title
    2. Generate description + tags → description string + tags list
    """
    # Load config
    config_path = os.path.join(BASE_DIR, "config.py")
    spec = importlib.util.spec_from_file_location("config", config_path)
    config_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(config_mod)
    channel_info = config_mod.CHANNEL_CONFIG

    # Load the directive for quality rules
    directive = load_directive("curator_agent.md")
    quality_rules = directive.get("Quality Rules", "")

    # Step 1: Generate title
    title_mod = load_script("generate_title.py")
    title, _ = execute_step(
        step_name="generate_title",
        step_function=title_mod.generate,
        step_args={"transcript": transcript, "directive_rules": quality_rules},
        logger=logger,
        annealing_mgr=annealing_mgr,
        quality_checker=lambda result: check_title_quality(result, transcript),
    )

    # Step 2: Generate description and tags
    desc_mod = load_script("generate_description.py")
    desc_result, _ = execute_step(
        step_name="generate_description",
        step_function=desc_mod.generate,
        step_args={
            "transcript": transcript,
            "title": title,
            "channel_info": channel_info,
            "directive_rules": quality_rules,
        },
        logger=logger,
        annealing_mgr=annealing_mgr,
        quality_checker=lambda result: check_description_quality(result["description"], result["tags"]),
    )

    # Merge tags into description (YouTube standard format)
    description = desc_result["description"]
    tags = desc_result["tags"]
    tags_block = "\n".join(tags)
    description = description.rstrip() + "\n\n" + tags_block

    return {
        "title": title,
        "description": description,
        "tags": tags,
    }


def _set_base_dir(base_dir: str):
    """Set base directory paths (used by lip sync endpoint on Modal)."""
    global BASE_DIR, DIRECTIVES_DIR, EXECUTION_DIR, KNOWLEDGE_BASE_DIR
    BASE_DIR = base_dir
    DIRECTIVES_DIR = os.path.join(BASE_DIR, "directives")
    EXECUTION_DIR = os.path.join(BASE_DIR, "execution")
    KNOWLEDGE_BASE_DIR = os.path.join(BASE_DIR, "knowledge_base")


def run_lipsync_flow(
    video_path: str,
    audio_path: str,
    models_dir: str,
    logger: RunLogger,
    annealing_mgr: AnnealingManager,
) -> str:
    """
    Execute the lip sync workflow:
    1. Sync lips using MuseTalk

    Args:
        video_path: Local path to input video file
        audio_path: Local path to input audio file
        models_dir: Path to cached MuseTalk model weights
        logger: RunLogger instance
        annealing_mgr: AnnealingManager instance

    Returns:
        Path to synced video file
    """
    # Load the directive
    load_directive("lipsync_agent.md")

    # Step 1: Sync lips
    sync_mod = load_script("sync_lips.py")
    synced_video_path, _ = execute_step(
        step_name="sync_lips",
        step_function=sync_mod.sync,
        step_args={
            "video_path": video_path,
            "audio_path": audio_path,
            "models_dir": models_dir,
        },
        logger=logger,
        annealing_mgr=annealing_mgr,
        quality_checker=lambda result: check_lipsync_quality(result),
        max_retries=1,
    )

    return synced_video_path


def run(transcript: str, base_dir: str = None) -> dict:
    """
    Main entry point — runs both agent flows and returns combined results.

    Args:
        transcript: The video transcript text
        base_dir: Override base directory (used by Modal deployment)

    Returns:
        Combined dict with thumbnail + title + description + tags
    """
    global BASE_DIR, DIRECTIVES_DIR, EXECUTION_DIR, KNOWLEDGE_BASE_DIR

    if base_dir:
        BASE_DIR = base_dir
        DIRECTIVES_DIR = os.path.join(BASE_DIR, "directives")
        EXECUTION_DIR = os.path.join(BASE_DIR, "execution")
        KNOWLEDGE_BASE_DIR = os.path.join(BASE_DIR, "knowledge_base")

    # Initialize logging and annealing
    logger = RunLogger(KNOWLEDGE_BASE_DIR)
    annealing_mgr = AnnealingManager(KNOWLEDGE_BASE_DIR)
    logger.start_run(transcript)

    result = {}

    # Run thumbnail generation
    try:
        thumbnail_result = run_thumbnail_flow(transcript, logger, annealing_mgr)
        result.update(thumbnail_result)
    except Exception as e:
        result["thumbnail_error"] = str(e)
        result["thumbnail_base64_list"] = []

    # Run YouTube curator
    try:
        curator_result = run_curator_flow(transcript, logger, annealing_mgr)
        result.update(curator_result)
    except Exception as e:
        result["curator_error"] = str(e)
        result["title"] = None
        result["description"] = None
        result["tags"] = None

    # Finalize logging and save lessons
    log_path = logger.end_run(result)
    annealing_mgr.save()
    result["log_path"] = log_path

    return result
