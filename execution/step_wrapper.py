"""
Universal step executor that ties together logging, annealing, quality checks, and retries.

Every execution step in the orchestrator goes through execute_step().
"""

import time
import requests
from execution.logger import RunLogger, get_traceback_string
from execution.annealing import AnnealingManager, analyze_error_for_lesson, analyze_quality_for_lessons


def is_transient_error(error: Exception) -> bool:
    """Determine if an error is transient (worth retrying)."""
    error_str = str(error).lower()

    # requests library errors
    if isinstance(error, requests.exceptions.Timeout):
        return True
    if isinstance(error, requests.exceptions.ConnectionError):
        return True

    # HTTP status codes in error messages
    if "429" in error_str or "rate limit" in error_str:
        return True
    if "503" in error_str or "service unavailable" in error_str:
        return True
    if "504" in error_str or "gateway timeout" in error_str:
        return True
    if "timeout" in error_str and "read" in error_str:
        return True

    # requests HTTPError with status code
    if isinstance(error, requests.exceptions.HTTPError) and hasattr(error, "response"):
        if error.response is not None and error.response.status_code in (429, 503, 504):
            return True

    return False


def exponential_backoff(attempt: int, base_delay: float = 2.0) -> float:
    """Calculate exponential backoff delay."""
    return base_delay * (2 ** (attempt - 1))


def execute_step(
    step_name: str,
    step_function: callable,
    step_args: dict,
    logger: RunLogger,
    annealing_mgr: AnnealingManager,
    quality_checker: callable = None,
    max_retries: int = 1,
):
    """
    Execute a step with logging, lesson injection, quality checks, and retry logic.

    Args:
        step_name: Name of the step (e.g., "generate_title")
        step_function: The execution function to call
        step_args: Dict of keyword arguments for step_function
        logger: RunLogger instance
        annealing_mgr: AnnealingManager instance
        quality_checker: Optional function to validate output quality
        max_retries: Max retry attempts for transient errors

    Returns:
        (result, quality_results) tuple
    """
    # 1. Get and inject lessons
    lessons = annealing_mgr.get_lessons_for_step(step_name)
    formatted_lessons = annealing_mgr.format_lessons_for_prompt(lessons)

    enriched_args = dict(step_args)
    if formatted_lessons:
        enriched_args["lessons"] = formatted_lessons

    # 2. Log step start
    inputs_summary = {k: len(str(v)) if isinstance(v, str) else type(v).__name__ for k, v in step_args.items()}
    inputs_summary["lessons_injected"] = len(lessons)
    step_id = logger.start_step(step_name, inputs_summary)

    # 3. Execute with retry logic
    attempts = 0
    last_error = None

    while attempts <= max_retries:
        try:
            start_time = time.monotonic()
            result = step_function(**enriched_args)
            api_latency = (time.monotonic() - start_time) * 1000

            # Log API call (approximate — we don't instrument inside scripts)
            logger.log_api_call(step_id, model=_guess_model(step_name), latency_ms=api_latency)

            # 4. Run quality checks
            quality_results = {}
            if quality_checker:
                try:
                    quality_results = quality_checker(result)
                except Exception:
                    quality_results = {"overall_passed": True, "issues": []}

                # Record lessons for quality failures
                if not quality_results.get("overall_passed", True):
                    quality_lessons = analyze_quality_for_lessons(quality_results, step_name)
                    for category, lesson_text in quality_lessons:
                        annealing_mgr.record_lesson(step_name, category, lesson_text)

                    # Retry on quality failure if retries remain
                    attempts += 1
                    if attempts <= max_retries:
                        lessons = annealing_mgr.get_lessons_for_step(step_name)
                        formatted_lessons = annealing_mgr.format_lessons_for_prompt(lessons)
                        if formatted_lessons:
                            enriched_args["lessons"] = formatted_lessons
                        logger.log_retry(step_id, attempts, 0, f"Quality check failed: {quality_results.get('issues', [])}")
                        continue

            # 5. Log success
            outputs_summary = _summarize_output(result)
            logger.end_step(step_id, success=True, outputs_summary=outputs_summary, quality_results=quality_results)

            return result, quality_results

        except Exception as e:
            last_error = e
            attempts += 1

            if attempts <= max_retries and is_transient_error(e):
                delay = exponential_backoff(attempts)
                logger.log_retry(step_id, attempts, delay, str(e))
                time.sleep(delay)
                continue
            else:
                # Non-transient or exhausted retries — log and record lesson
                error_details = {
                    "error_type": type(e).__name__,
                    "message": str(e),
                    "traceback": get_traceback_string(),
                    "retries_attempted": attempts - 1,
                }
                logger.end_step(step_id, success=False, error_details=error_details)

                category, lesson_text = analyze_error_for_lesson(error_details, step_name)
                annealing_mgr.record_lesson(step_name, category, lesson_text, error_details)

                raise


def _guess_model(step_name: str) -> str:
    """Guess which AI model a step uses (for logging)."""
    thumbnail_steps = {"analyze_thumbnails", "extract_concept"}
    if step_name in thumbnail_steps or step_name.startswith("generate_thumbnail"):
        return "google/gemini-2.5-flash"
    if step_name == "sync_lips":
        return "musetalk/self-hosted"
    return "anthropic/claude-sonnet-4"


def _summarize_output(result) -> dict:
    """Create a safe summary of step output for logging."""
    if isinstance(result, str):
        return {"type": "str", "length": len(result)}
    if isinstance(result, dict):
        return {"type": "dict", "keys": list(result.keys())}
    if result is None:
        return {"type": "None"}
    return {"type": type(result).__name__}
