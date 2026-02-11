"""
Generate a YouTube thumbnail image using Gemini image generation via OpenRouter.

Input: thumbnail_concept (str), lang (str), knowledge_base_path (str)
Output: base64-encoded PNG string

Sends actual channel thumbnails as style references + founder photos so the
generated thumbnail matches the channel's visual branding and features the founder.
"""

import os
import base64
import glob
import io
import requests
from PIL import Image


API_BASE_URL = os.environ.get("IMAGE_API_BASE_URL", "https://openrouter.ai/api/v1")
API_URL = API_BASE_URL.rstrip("/") + "/chat/completions"


def _load_images_from_dir(directory: str, max_count: int = 3, max_size: int = 512) -> list:
    """Load and compress images from a directory.

    Returns list of base64 data URI strings, resized to max_size px.
    """
    if not os.path.isdir(directory):
        return []

    image_files = []
    for ext in ("*.jpg", "*.jpeg", "*.png"):
        image_files.extend(glob.glob(os.path.join(directory, ext)))

    if not image_files:
        return []

    data_uris = []
    for filepath in sorted(image_files)[:max_count]:
        img = Image.open(filepath)
        img.thumbnail((max_size, max_size), Image.LANCZOS)
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=80)
        b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
        data_uris.append(f"data:image/jpeg;base64,{b64}")

    return data_uris


def generate(thumbnail_concept: str, lang: str = "en", knowledge_base_path: str = "", lessons: str = "", founder_appearance: str = "") -> str:
    """Generate a thumbnail image and return it as a base64-encoded PNG string."""
    # Load style reference thumbnails (language-specific)
    style_dir = os.path.join(knowledge_base_path, f"thumbnails_{lang}") if knowledge_base_path else ""
    style_images = _load_images_from_dir(style_dir, max_count=3, max_size=512) if style_dir else []

    # Load founder reference photos
    founder_dir = os.path.join(knowledge_base_path, "founder") if knowledge_base_path else ""
    founder_images = _load_images_from_dir(founder_dir, max_count=2, max_size=512) if founder_dir else []

    lang_name = "English" if lang == "en" else "German"

    prompt = (
        "Generate a YouTube thumbnail that matches the EXACT visual style of the "
        "STYLE REFERENCE thumbnails below. Copy their layout, colors, lighting, "
        "dark background, and text banner style precisely.\n\n"
        f"CONCEPT: {thumbnail_concept}\n\n"
        f"LANGUAGE: ALL text in the thumbnail MUST be in {lang_name}.\n\n"
        "REQUIREMENTS:\n"
        "- MUST be exactly 16:9 landscape orientation at 1280x720 resolution. Width MUST be "
        "significantly wider than height (like a widescreen TV). Do NOT generate square, "
        "portrait, or squished/stretched images — maintain natural proportions.\n"
        "- Text overlay: max 5 words, in the same banner style as the references\n"
        "- Eye-catching, high contrast, professional quality\n"
        "- Must look like a real YouTube thumbnail, not AI art\n"
    )

    if founder_images:
        appearance_desc = f" — {founder_appearance}" if founder_appearance else ""
        prompt += (
            "\nFOUNDER (CRITICAL): The person in the thumbnail MUST match the "
            f"FOUNDER REFERENCE photos below exactly{appearance_desc}. "
            "Do NOT generate a different person.\n\n"
            "EXPRESSION (CRITICAL): The founder's facial expression MUST match the "
            "emotional tone of the concept. Examples:\n"
            "- If the concept involves failure/problems → concerned, serious, or shocked expression\n"
            "- If the concept involves success/results → confident smile, excited expression\n"
            "- If the concept involves money/revenue → surprised or impressed expression\n"
            "- If the concept involves a warning → worried, stern expression\n"
            "Exaggerated expressions grab more attention at small sizes. Do NOT use a neutral pose.\n\n"
            "STYLE GUARD: The thumbnail should be FOUNDER-CENTRIC — the founder's face and "
            "expression are the visual anchor. However, it must NOT look random, chaotic, or "
            "unprofessional. Every element (background, infographics, text) should support the "
            "concept and feel intentional. Avoid generic stock-photo compositions or overly "
            "busy layouts. Think: clean, bold, emotional, and on-brand.\n"
        )

    prompt += (
        "\nINFOGRAPHICS: Include bold, UNIQUE visual elements that directly relate to the "
        "specific topic — NOT generic AI/tech icons. Examples:\n"
        "- For a revenue topic → dollar signs, charts trending up, specific numbers\n"
        "- For a failure topic → red X marks, broken elements, warning signs\n"
        "- For a comparison → side-by-side visuals, versus graphics\n"
        "Be creative and specific to the concept. Avoid generic circuit/brain/robot imagery.\n"
    )

    if lessons:
        prompt += f"\n{lessons}"

    # Build multimodal content: text + style refs + founder refs
    content = [{"type": "text", "text": prompt}]

    for data_uri in style_images:
        content.append({
            "type": "image_url",
            "image_url": {"url": data_uri},
        })

    for data_uri in founder_images:
        content.append({
            "type": "image_url",
            "image_url": {"url": data_uri},
        })

    headers = {
        "Authorization": f"Bearer {os.environ.get('IMAGE_API_KEY', os.environ.get('OPENROUTER_API_KEY', ''))}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": os.environ.get("IMAGE_MODEL", "google/gemini-2.5-flash-image"),
        "modalities": ["image", "text"],
        "messages": [
            {"role": "user", "content": content}
        ],
    }

    response = requests.post(API_URL, headers=headers, json=payload, timeout=120)
    response.raise_for_status()
    data = response.json()

    # Extract image from response
    message = data["choices"][0]["message"]

    # Check for images in the "images" array (OpenRouter image generation response)
    if "images" in message:
        for img in message["images"]:
            if img.get("type") == "image_url":
                image_url = img["image_url"]["url"]
                if image_url.startswith("data:"):
                    return image_url.split(",", 1)[1]
                img_response = requests.get(image_url, timeout=30)
                img_response.raise_for_status()
                return base64.b64encode(img_response.content).decode("utf-8")

    # Check if content is a list (multimodal response with image parts)
    if isinstance(message.get("content"), list):
        for part in message["content"]:
            if part.get("type") == "image_url":
                image_url = part["image_url"]["url"]
                if image_url.startswith("data:"):
                    return image_url.split(",", 1)[1]
                img_response = requests.get(image_url, timeout=30)
                img_response.raise_for_status()
                return base64.b64encode(img_response.content).decode("utf-8")

    # If response is text-only, raise so the orchestrator knows image gen failed
    content = message.get("content", "")
    if isinstance(content, str):
        preview = content[:200]
    else:
        preview = str(content)[:200]
    raise ValueError(
        "Gemini returned text instead of an image. "
        "This may mean image generation is not available through this OpenRouter model. "
        f"Response: {preview}"
    )
