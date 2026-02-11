"""
Analyze existing channel thumbnails using a pre-computed style profile.

If style_profile.json exists in knowledge_base/, reads it directly (no API call).
If not, falls back to live Gemini Vision analysis of the first 10 images.

To build/update the style profile from ALL thumbnails, run:
    python execution/build_style_profile.py
"""

import os
import json
import base64
import glob
from openai import OpenAI


def get_client():
    return OpenAI(
        base_url=os.environ.get("IMAGE_API_BASE_URL", "https://openrouter.ai/api/v1"),
        api_key=os.environ.get("IMAGE_API_KEY", os.environ.get("OPENROUTER_API_KEY", "")),
    )


def analyze(knowledge_base_path: str, lessons: str = "") -> str:
    """Return the channel's style summary.

    Uses pre-computed style_profile.json if available (covers ALL thumbnails).
    Falls back to live vision analysis if the profile hasn't been built yet.
    """
    profile_path = os.path.join(knowledge_base_path, "style_profile.json")

    # Prefer pre-computed profile (covers all thumbnails, no API call needed)
    if os.path.exists(profile_path):
        with open(profile_path, "r", encoding="utf-8") as f:
            profile = json.load(f)

        # Build a rich text summary from the structured profile
        sections = []
        for key in ["color_palette", "typography", "faces_and_people", "layout",
                     "branding", "emotional_tone", "unique_patterns"]:
            if key in profile:
                label = key.replace("_", " ").title()
                sections.append(f"{label}: {profile[key]}")

        if "summary" in profile:
            sections.insert(0, f"Overall: {profile['summary']}")

        metadata = profile.get("_metadata", {})
        count = metadata.get("total_thumbnails_analyzed", "unknown")
        sections.append(f"\n(Style profile built from {count} thumbnails)")

        return "\n\n".join(sections)

    # Fallback: live analysis of first 10 images
    return _live_analyze(knowledge_base_path)


def _live_analyze(knowledge_base_path: str) -> str:
    """Fallback: send up to 10 images to Gemini Vision for live analysis."""
    client = get_client()

    image_extensions = ("*.png", "*.jpg", "*.jpeg", "*.webp")
    image_files = []
    for ext in image_extensions:
        image_files.extend(glob.glob(os.path.join(knowledge_base_path, ext)))

    if not image_files:
        raise ValueError(f"No images found in {knowledge_base_path}")

    content_blocks = []
    for filepath in sorted(image_files)[:10]:
        with open(filepath, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")

        ext = os.path.splitext(filepath)[1].lower()
        mime_map = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
        mime_type = mime_map.get(ext, "image/png")

        content_blocks.append({
            "type": "image_url",
            "image_url": {"url": f"data:{mime_type};base64,{image_data}"},
        })

    response = client.chat.completions.create(
        model=os.environ.get("IMAGE_ANALYSIS_MODEL", "google/gemini-2.5-flash"),
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            "Analyze these YouTube thumbnails from the same channel. "
                            "Describe the consistent visual style in detail:\n"
                            "- Dominant colors and color scheme\n"
                            "- Text overlay style (font weight, size, color, position)\n"
                            "- Use of faces/people (expressions, positioning)\n"
                            "- Layout and composition patterns\n"
                            "- Branding elements (logos, recurring graphics)\n"
                            "- Emotional tone and energy level\n\n"
                            "Be specific and concise. This summary will be used to generate "
                            "new thumbnails that match this exact style."
                        ),
                    },
                    *content_blocks,
                ],
            }
        ],
    )

    return response.choices[0].message.content
