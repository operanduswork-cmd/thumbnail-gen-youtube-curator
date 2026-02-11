"""
Generate a CTR-optimized YouTube title from a transcript using an LLM.

Input: transcript (str), directive_rules (str)
Output: single title string (max 70 characters)
"""

import os
from openai import OpenAI


def get_client():
    return OpenAI(
        base_url=os.environ.get("LLM_API_BASE_URL", "https://openrouter.ai/api/v1"),
        api_key=os.environ.get("LLM_API_KEY", os.environ.get("OPENROUTER_API_KEY", "")),
    )


def generate(transcript: str, directive_rules: str, lessons: str = "") -> str:
    """Generate a CTR-driven YouTube title from the transcript."""
    client = get_client()

    system_content = (
        "You are a YouTube title expert who specializes in high-CTR titles. "
        "You write titles that make people stop scrolling and click.\n\n"
        f"RULES:\n{directive_rules}"
    )
    if lessons:
        system_content += f"\n\n{lessons}"

    response = client.chat.completions.create(
        model=os.environ.get("LLM_MODEL", "anthropic/claude-sonnet-4"),
        messages=[
            {
                "role": "system",
                "content": system_content,
            },
            {
                "role": "user",
                "content": (
                    "Based on this video transcript, generate a single CTR-optimized "
                    "YouTube title. The title must:\n"
                    "- Be under 70 characters\n"
                    "- Reference specific content from the transcript (not generic)\n"
                    "- Use one of these proven patterns:\n"
                    "  * Curiosity gap: 'I Tried X for 30 Days... Here's What Happened'\n"
                    "  * Bold claim: 'The ONLY Way to X in 2025'\n"
                    "  * Number + benefit: '7 Mistakes That Are Killing Your X'\n"
                    "  * Direct value: 'How to X Without Y'\n\n"
                    "LANGUAGE: Output the title in the SAME language as the transcript. "
                    "If the transcript is in German, write a German title. "
                    "If in English, write an English title.\n\n"
                    "Respond with ONLY the title. Nothing else.\n\n"
                    f"TRANSCRIPT:\n{transcript}"
                ),
            },
        ],
    )

    return response.choices[0].message.content.strip().strip('"')
