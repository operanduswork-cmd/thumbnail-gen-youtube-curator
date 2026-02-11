"""
Enhance a thumbnail image using Pillow — no API calls.

Input: base64-encoded PNG/JPEG string
Output: enhanced base64-encoded PNG string

Operations: upscale to 1280x720, sharpen, boost contrast.
"""

import base64
import io

from PIL import Image, ImageEnhance, ImageFilter, ImageOps


TARGET_SIZE = (1280, 720)


def enhance(thumbnail_base64: str, **kwargs) -> str:
    """Enhance a thumbnail image and return it as a base64-encoded PNG string."""
    img_bytes = base64.b64decode(thumbnail_base64)
    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")

    # Fit to 1280x720 — center-crops to 16:9 aspect ratio, no squishing
    img = ImageOps.fit(img, TARGET_SIZE, Image.LANCZOS)

    # Sharpen
    img = img.filter(ImageFilter.SHARPEN)

    # Boost contrast slightly
    img = ImageEnhance.Contrast(img).enhance(1.15)

    # Boost color saturation slightly
    img = ImageEnhance.Color(img).enhance(1.1)

    # Encode back to base64 PNG
    buffer = io.BytesIO()
    img.save(buffer, format="PNG", optimize=True)
    return base64.b64encode(buffer.getvalue()).decode("utf-8")
