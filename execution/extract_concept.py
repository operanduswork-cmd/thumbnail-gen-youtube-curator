"""
Extract the most clickable/compelling moment from a transcript for thumbnail concept.

Input: transcript string
Output: dict with 'concept' (str, 5-10 words) and 'lang' ('en' or 'de')
"""

import os
import json
from openai import OpenAI


def get_client():
    return OpenAI(
        base_url=os.environ.get("LLM_API_BASE_URL", "https://openrouter.ai/api/v1"),
        api_key=os.environ.get("LLM_API_KEY", os.environ.get("OPENROUTER_API_KEY", "")),
    )


def extract(transcript: str, lessons: str = "") -> dict:
    """Extract the single most thumbnail-worthy moment from the transcript.

    Returns dict: {"concept": "short visual scene description", "lang": "en" or "de"}
    """
    client = get_client()

    user_content = (
        "TASK: Read this transcript and do two things:\n"
        "1. Detect the language (English or German)\n"
        "2. Extract the SINGLE most clickable, thumbnail-worthy moment\n\n"
        "CRITICAL RULES:\n"
        "- Your concept MUST be in the SAME language as the transcript\n"
        "- Your concept MUST be 5-10 words only — a short visual scene description\n"
        "- Your concept MUST reference specific content from the transcript\n"
        "- Do NOT invent fictional scenes, characters, or objects not mentioned\n"
        "- Focus on: shocking results, bold claims, emotional peaks, or dramatic visuals\n"
        "- The transcript may be very short (even a few sentences). Still infer the full context, "
        "topic, and emotional tone from whatever is provided. Do NOT refuse or produce a vague "
        "concept just because the transcript is brief.\n\n"
        "Respond with ONLY valid JSON in this exact format:\n"
        '{"concept": "short visual scene in 5-10 words", "lang": "en"}\n\n'
        "lang must be \"en\" for English or \"de\" for German.\n"
    )

    if lessons:
        user_content += f"\n{lessons}\n"

    user_content += f"\nTRANSCRIPT:\n{transcript}"

    response = client.chat.completions.create(
        model=os.environ.get("LLM_MODEL", "anthropic/claude-sonnet-4"),
        messages=[
            {"role": "user", "content": user_content}
        ],
    )

    raw = response.choices[0].message.content.strip()

    # Handle potential markdown code blocks
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        raw = raw.rsplit("```", 1)[0]

    result = json.loads(raw)

    # Validate
    if "concept" not in result or "lang" not in result:
        raise ValueError(f"Missing concept or lang in response: {raw[:200]}")
    if result["lang"] not in ("en", "de"):
        result["lang"] = "en"  # default fallback

    return result
