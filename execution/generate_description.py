"""
Generate a YouTube description and tags using an LLM.

Input: transcript (str), title (str), channel_info (dict), directive_rules (str)
Output: dict with 'description' (str) and 'tags' (list[str])
"""

import os
import json
from openai import OpenAI


def get_client():
    return OpenAI(
        base_url=os.environ.get("LLM_API_BASE_URL", "https://openrouter.ai/api/v1"),
        api_key=os.environ.get("LLM_API_KEY", os.environ.get("OPENROUTER_API_KEY", "")),
    )


def generate(transcript: str, title: str, channel_info: dict, directive_rules: str, lessons: str = "") -> dict:
    """Generate a YouTube description and tags from the transcript.

    The AI generates ONLY the custom video-specific section.
    The fixed CTA boilerplate from config is appended programmatically.
    """
    client = get_client()

    hashtags = " ".join(channel_info.get("brand_hashtags", []))

    channel_name = channel_info.get("channel_name", "this channel")
    niche = channel_info.get("channel_niche", "")
    niche_desc = f", specializing in {niche}" if niche else ""
    system_content = (
        f"You are a YouTube SEO expert for {channel_name}{niche_desc}. "
        "You write video descriptions that are informative, engaging, and SEO-optimized.\n\n"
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
                    "Generate the CUSTOM video-specific section of a YouTube description, "
                    "plus tags. Do NOT include any CTA, social links, or channel boilerplate — "
                    "that gets added separately.\n\n"
                    f"VIDEO TITLE: {title}\n\n"
                    f"CHANNEL: {channel_info.get('channel_name', 'this channel')}\n"
                    f"NICHE: {channel_info.get('channel_niche', '')}\n"
                    f"AUDIENCE: {channel_info.get('target_audience', '')}\n\n"
                    "DESCRIPTION REQUIREMENTS:\n"
                    "- Start with a compelling 1-2 line hook (visible before 'Show More')\n"
                    "- If there's a guest, mention who they are and their credentials\n"
                    "- List the key topics/takeaways discussed (use bullet points or a list)\n"
                    "- Write in a professional but engaging tone\n"
                    "- Do NOT add social links, CTAs, hashtags, or boilerplate — only the video-specific content\n\n"
                    "TAGS REQUIREMENTS:\n"
                    "- 10-15 relevant tags\n"
                    "- Mix of broad topic tags and specific long-tail tags\n"
                    f"- Include brand-relevant tags like: {hashtags}\n\n"
                    "LANGUAGE: Write the description and tags in the SAME language as the transcript. "
                    "If the transcript is in German, write in German. "
                    "If in English, write in English.\n\n"
                    "Respond with ONLY valid JSON in this exact format:\n"
                    '{"description": "the custom video section only", "tags": ["tag1", "tag2", ...]}\n\n'
                    f"TRANSCRIPT:\n{transcript}"
                ),
            },
        ],
    )

    raw = response.choices[0].message.content.strip()

    # Handle potential markdown code blocks in response
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]  # Remove first line (```json)
        raw = raw.rsplit("```", 1)[0]  # Remove closing ```

    result = json.loads(raw)

    # Append the fixed CTA boilerplate (never AI-generated, always exact)
    cta = channel_info.get("cta_boilerplate", "")
    if cta:
        result["description"] = result["description"].rstrip() + "\n\n" + cta

    return result
