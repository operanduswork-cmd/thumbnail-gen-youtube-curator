"""
Self-annealing protocol — learns from failures and quality issues.

Stores lessons in knowledge_base/annealing.json.
Lessons are injected into future AI prompts so the system improves over time.
"""

import os
import json
from datetime import datetime, timezone


class AnnealingManager:
    """Manages accumulated lessons from past runs."""

    def __init__(self, knowledge_base_path: str):
        self._path = os.path.join(knowledge_base_path, "annealing.json")
        self._data = self._load()

    def _load(self) -> dict:
        """Load annealing.json or create empty structure."""
        if os.path.exists(self._path):
            try:
                with open(self._path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                pass
        return {"version": "1.0", "lessons": {}}

    def get_lessons_for_step(self, step_name: str) -> list:
        """Get lessons for a step, sorted by weight (highest first)."""
        lessons = self._data.get("lessons", {}).get(step_name, [])
        return sorted(lessons, key=lambda x: x.get("weight", 0), reverse=True)

    def record_lesson(
        self,
        step_name: str,
        category: str,
        lesson_text: str,
        context: dict = None,
    ) -> None:
        """Record a new lesson or increment weight if similar exists."""
        if step_name not in self._data["lessons"]:
            self._data["lessons"][step_name] = []

        step_lessons = self._data["lessons"][step_name]
        now = datetime.now(timezone.utc).isoformat()

        # Check for duplicate (case-insensitive substring match)
        for existing in step_lessons:
            if self._is_similar(lesson_text, existing["lesson"]):
                existing["weight"] = existing.get("weight", 1) + 1
                existing["last_seen"] = now
                if context:
                    existing["last_context"] = context
                return

        # New lesson
        step_lessons.append({
            "category": category,
            "lesson": lesson_text,
            "weight": 1,
            "first_seen": now,
            "last_seen": now,
            "last_context": context,
        })

    def format_lessons_for_prompt(self, lessons: list) -> str:
        """Format lessons as text to inject into AI prompts."""
        if not lessons:
            return ""

        # Only include top 5 lessons by weight to avoid prompt bloat
        top_lessons = lessons[:5]
        lines = ["LESSONS FROM PAST RUNS (follow these strictly):"]
        for lesson in top_lessons:
            weight = lesson.get("weight", 1)
            text = lesson["lesson"]
            if weight > 3:
                lines.append(f"- CRITICAL ({weight}x): {text}")
            else:
                lines.append(f"- ({weight}x): {text}")
        return "\n".join(lines)

    def save(self) -> None:
        """Persist annealing.json to disk."""
        self._data["last_updated"] = datetime.now(timezone.utc).isoformat()
        try:
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2, ensure_ascii=False)
        except Exception:
            pass  # Don't let save failures break the pipeline

    @staticmethod
    def _is_similar(new_text: str, existing_text: str) -> bool:
        """Check if two lessons are essentially the same."""
        # Normalize for comparison
        a = new_text.lower().strip()
        b = existing_text.lower().strip()
        # Exact match or one contains the other
        if a == b:
            return True
        if len(a) > 20 and len(b) > 20:
            # Check if first 40 chars match (same root issue)
            return a[:40] == b[:40]
        return False


def analyze_error_for_lesson(error_details: dict, step_name: str) -> tuple:
    """Extract category + lesson text from an error.

    Returns: (category, lesson_text)
    """
    error_type = error_details.get("error_type", "")
    message = error_details.get("message", "").lower()

    # Rate limiting
    if "429" in message or "rate limit" in message:
        return ("api_errors", "Rate limit hit — reduce request frequency or add delay between steps")

    # Service unavailable
    if "503" in message or "service unavailable" in message:
        return ("api_errors", "Service temporarily unavailable — retry after short delay")

    # Timeout
    if "timeout" in message:
        return ("api_errors", f"Timeout in {step_name} — consider shorter prompts or simpler requests")

    # Auth
    if "401" in message or "unauthorized" in message:
        return ("api_errors", "API key invalid or expired — check IMAGE_API_KEY / LLM_API_KEY in your .env")

    # Image gen returned text
    if "text instead of" in message:
        return ("prompt_improvements", "Model returned text instead of image — emphasize 'GENERATE IMAGE ONLY, no text descriptions' in prompt")

    # JSON parse failure
    if error_type == "JSONDecodeError" or "json" in message:
        return ("api_errors", "Response was not valid JSON — add 'Respond with ONLY valid JSON, no markdown' to prompt")

    # Generic
    return ("api_errors", f"Error in {step_name}: {error_details.get('message', 'unknown')[:100]}")


def analyze_quality_for_lessons(quality_results: dict, step_name: str) -> list:
    """Extract lessons from quality check failures.

    Returns: list of (category, lesson_text) tuples
    """
    lessons = []
    issues = quality_results.get("issues", [])

    for issue in issues:
        issue_lower = issue.lower()

        if "70 char" in issue_lower or "title" in issue_lower and "length" in issue_lower:
            lessons.append(("quality_issues", "Title exceeded 70 chars — add 'CRITICAL: title MUST be under 70 characters, count carefully' to prompt"))
        elif "generic" in issue_lower:
            lessons.append(("quality_issues", "Output was too generic — emphasize 'reference SPECIFIC content from the transcript'"))
        elif "tags count" in issue_lower:
            lessons.append(("quality_issues", "Wrong number of tags — enforce 'exactly 10-15 tags, no more no less'"))
        elif "duplicate" in issue_lower:
            lessons.append(("quality_issues", "Duplicate tags found — add 'all tags must be unique'"))
        elif "abstract" in issue_lower or "visual" in issue_lower:
            lessons.append(("quality_issues", "Concept too abstract — require 'describe concrete visual scene with specific objects, people, and settings'"))
        elif "hook" in issue_lower:
            lessons.append(("quality_issues", "Description lacks hook — emphasize 'first 2 lines MUST grab attention before Show More'"))
        elif "image" in issue_lower and "header" in issue_lower:
            lessons.append(("prompt_improvements", "Response was not a valid image — retry with 'you MUST generate an actual image file'"))
        else:
            lessons.append(("quality_issues", f"Quality issue in {step_name}: {issue}"))

    return lessons
