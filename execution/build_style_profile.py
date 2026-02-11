"""
Build a comprehensive style profile from ALL thumbnails in the knowledge base.

Run this script once, or whenever you add new thumbnails:
    python execution/build_style_profile.py

It processes all thumbnails in batches, then synthesizes a single style profile
and saves it to knowledge_base/style_profile.json.
"""

import os
import sys
import base64
import glob
import json
from openai import OpenAI


def get_client():
    return OpenAI(
        base_url=os.environ.get("IMAGE_API_BASE_URL", "https://openrouter.ai/api/v1"),
        api_key=os.environ.get("IMAGE_API_KEY", os.environ.get("OPENROUTER_API_KEY", "")),
    )


def load_image_as_block(filepath: str) -> dict:
    """Read a single image file and return as a base64 content block."""
    with open(filepath, "rb") as f:
        image_data = base64.b64encode(f.read()).decode("utf-8")

    ext = os.path.splitext(filepath)[1].lower()
    mime_map = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
    mime_type = mime_map.get(ext, "image/png")

    return {
        "type": "image_url",
        "image_url": {"url": f"data:{mime_type};base64,{image_data}"},
    }


def get_all_image_files(knowledge_base_path: str) -> list[str]:
    """Find all image files in the knowledge base."""
    image_extensions = ("*.png", "*.jpg", "*.jpeg", "*.webp")
    image_files = []
    for ext in image_extensions:
        image_files.extend(glob.glob(os.path.join(knowledge_base_path, ext)))
    return sorted(image_files)


def analyze_batch(client, image_files: list[str], batch_num: int) -> str:
    """Send a batch of images to Gemini Vision and get a style analysis."""
    image_blocks = [load_image_as_block(f) for f in image_files]
    filenames = [os.path.basename(f) for f in image_files]

    print(f"  Batch {batch_num}: analyzing {len(image_files)} thumbnails ({', '.join(filenames)})")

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
                            "For each thumbnail, describe:\n"
                            "- Colors and color scheme\n"
                            "- Text overlay (words, font style, color, position)\n"
                            "- Use of faces/people (expressions, positioning)\n"
                            "- Layout and composition\n"
                            "- Branding elements\n"
                            "- Emotional tone\n\n"
                            "Then summarize the CONSISTENT patterns across all of them. "
                            "Be specific and detailed."
                        ),
                    },
                    *image_blocks,
                ],
            }
        ],
    )

    return response.choices[0].message.content


def synthesize_profile(client, batch_analyses: list[str], total_thumbnails: int) -> dict:
    """Combine all batch analyses into one comprehensive style profile."""
    combined = "\n\n---\n\n".join(
        f"BATCH {i+1} ANALYSIS:\n{analysis}"
        for i, analysis in enumerate(batch_analyses)
    )

    print(f"\n  Synthesizing {len(batch_analyses)} batch analyses into final profile...")

    response = client.chat.completions.create(
        model=os.environ.get("IMAGE_ANALYSIS_MODEL", "google/gemini-2.5-flash"),
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a visual brand analyst. You will receive multiple analyses of "
                    "YouTube thumbnails from the same channel, done in batches. Your job is to "
                    "synthesize ALL of them into ONE comprehensive, definitive style profile."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Below are style analyses from {len(batch_analyses)} batches covering "
                    f"{total_thumbnails} total thumbnails from the same YouTube channel.\n\n"
                    "Synthesize these into a SINGLE comprehensive style profile. Include:\n\n"
                    "1. COLOR PALETTE: The exact dominant colors, accent colors, and how they're used\n"
                    "2. TYPOGRAPHY: Font styles, weights, sizes, colors, positioning of text overlays\n"
                    "3. FACES & PEOPLE: How faces/people are used — expressions, cropping, positioning\n"
                    "4. LAYOUT: Common compositions, element placement, use of space\n"
                    "5. BRANDING: Recurring logos, graphics, watermarks, or visual signatures\n"
                    "6. EMOTIONAL TONE: The overall vibe and energy level\n"
                    "7. UNIQUE PATTERNS: Anything distinctive that makes this channel recognizable\n\n"
                    "Be extremely specific — this profile will be used to generate new thumbnails "
                    "that must be visually indistinguishable from the originals.\n\n"
                    "Respond with ONLY valid JSON in this format:\n"
                    "{\n"
                    '  "color_palette": "detailed description",\n'
                    '  "typography": "detailed description",\n'
                    '  "faces_and_people": "detailed description",\n'
                    '  "layout": "detailed description",\n'
                    '  "branding": "detailed description",\n'
                    '  "emotional_tone": "detailed description",\n'
                    '  "unique_patterns": "detailed description",\n'
                    '  "summary": "a concise 2-3 sentence overall style description"\n'
                    "}\n\n"
                    f"{combined}"
                ),
            },
        ],
    )

    raw = response.choices[0].message.content.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        raw = raw.rsplit("```", 1)[0]

    # Clean control characters that can break JSON parsing
    import re
    raw = re.sub(r'[\x00-\x1f\x7f]', lambda m: ' ' if m.group() not in ('\n', '\r', '\t') else m.group(), raw)
    # Replace literal newlines inside JSON string values with \n
    raw = raw.replace('\n', '\\n').replace('\r', '').replace('\t', ' ')
    # But fix the structural JSON newlines back (between keys)
    raw = raw.replace('\\n{', '\n{').replace('}\\n', '}\n')
    raw = raw.replace('\\n}', '\n}').replace('{\\n', '{\n')
    raw = raw.replace(',\\n', ',\n').replace('\\n"', '\n"')

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # If structured JSON still fails, wrap the raw text as a simple profile
        return {
            "color_palette": "",
            "typography": "",
            "faces_and_people": "",
            "layout": "",
            "branding": "",
            "emotional_tone": "",
            "unique_patterns": "",
            "summary": response.choices[0].message.content.strip()[:2000],
        }


def build(knowledge_base_path: str) -> dict:
    """Main function — build style profile from all thumbnails."""
    client = get_client()

    image_files = get_all_image_files(knowledge_base_path)
    if not image_files:
        raise ValueError(f"No images found in {knowledge_base_path}")

    print(f"Found {len(image_files)} thumbnails in {knowledge_base_path}")

    # Process in batches of 8
    batch_size = 8
    batches = [image_files[i:i + batch_size] for i in range(0, len(image_files), batch_size)]
    print(f"Processing in {len(batches)} batches of up to {batch_size}...\n")

    batch_analyses = []
    for i, batch in enumerate(batches):
        analysis = analyze_batch(client, batch, i + 1)
        batch_analyses.append(analysis)

    # Synthesize into one profile
    profile = synthesize_profile(client, batch_analyses, len(image_files))

    # Add metadata
    profile["_metadata"] = {
        "total_thumbnails_analyzed": len(image_files),
        "thumbnail_files": [os.path.basename(f) for f in image_files],
        "batches_processed": len(batches),
    }

    # Save to JSON
    output_path = os.path.join(knowledge_base_path, "style_profile.json")
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(profile, f, indent=2, ensure_ascii=False)

    print(f"\nStyle profile saved to {output_path}")
    print(f"Analyzed {len(image_files)} thumbnails across {len(batches)} batches.")

    return profile


if __name__ == "__main__":
    # When run directly, use the knowledge_base/ folder relative to project root
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    kb_path = os.path.join(base_dir, "knowledge_base")
    build(kb_path)
