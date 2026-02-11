"""
Interactive setup wizard for the YouTube Thumbnail Generator & Curator.

Run this once after cloning the repo:
    python setup.py

It generates your config.py and .env with your channel details and API keys.
"""

import os
import sys
import getpass
import shutil

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_PATH = os.path.join(BASE_DIR, "config.template.py")
CONFIG_PATH = os.path.join(BASE_DIR, "config.py")
ENV_PATH = os.path.join(BASE_DIR, ".env")


def ask(prompt: str, default: str = "", required: bool = False) -> str:
    """Prompt the user for input with optional default."""
    suffix = f" [{default}]" if default else ""
    while True:
        value = input(f"  {prompt}{suffix}: ").strip()
        if not value and default:
            return default
        if not value and required:
            print("    ^ This field is required.")
            continue
        return value


def ask_multiline(prompt: str) -> str:
    """Prompt for multi-line input. Empty line to finish."""
    print(f"  {prompt}")
    print("  (Type your text. Press Enter on an empty line to finish.)")
    lines = []
    while True:
        line = input("  > ")
        if line == "":
            break
        lines.append(line)
    return "\n".join(lines)


def ask_choice(prompt: str, options: list[str]) -> str:
    """Prompt the user to pick from numbered options."""
    print(f"\n  {prompt}")
    for i, option in enumerate(options, 1):
        print(f"    {i}. {option}")
    while True:
        choice = input(f"  Choose [1-{len(options)}]: ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(options):
            return options[int(choice) - 1]
        print(f"    ^ Enter a number between 1 and {len(options)}.")


def check_file_exists(path: str, name: str) -> bool:
    """Warn if file exists and ask to overwrite."""
    if os.path.exists(path):
        overwrite = input(f"\n  {name} already exists. Overwrite? [y/N]: ").strip().lower()
        if overwrite != "y":
            print(f"    Skipping {name}.")
            return False
    return True


def generate_default_cta(info: dict) -> str:
    """Generate a default CTA boilerplate from channel info."""
    parts = []

    if info.get("channel_niche"):
        parts.append(f"Want to learn more about {info['channel_niche']}? Subscribe and hit the bell!")
    else:
        parts.append("If you found this valuable, subscribe and hit the bell!")

    if info.get("website"):
        parts.append(f"\nLearn more: {info['website']}")

    socials = []
    if info.get("linkedin"):
        socials.append(f"LinkedIn: {info['linkedin']}")
    if info.get("instagram"):
        socials.append(f"Instagram: {info['instagram']}")
    if info.get("x_twitter"):
        socials.append(f"X/Twitter: {info['x_twitter']}")

    if socials:
        parts.append("\nFollow me:\n" + "\n".join(f"  {s}" for s in socials))

    hashtags = info.get("brand_hashtags", "")
    if hashtags:
        parts.append(f"\n{hashtags}")

    if info.get("support_email"):
        parts.append(f"\nFor inquiries: {info['support_email']}")

    return "\n".join(parts)


def main():
    print()
    print("=" * 60)
    print("  YouTube Thumbnail Generator & Curator — Setup Wizard")
    print("=" * 60)
    print()
    print("  This wizard will create your config.py and .env file.")
    print("  You can re-run this anytime to update your settings.")
    print()

    # -------------------------------------------------------------------------
    # Step 1: API Configuration
    # -------------------------------------------------------------------------
    print("-" * 60)
    print("  STEP 1: API Configuration")
    print("-" * 60)
    print()

    provider = ask_choice(
        "How do you want to connect to AI models?",
        [
            "OpenRouter for everything (recommended — one API key)",
            "Separate providers (different keys for image gen vs LLM)",
        ],
    )

    if "OpenRouter" in provider:
        print()
        print("  Get your API key at: https://openrouter.ai/keys")
        api_key = getpass.getpass("  OpenRouter API key: ").strip()
        while not api_key:
            print("    ^ API key is required.")
            api_key = getpass.getpass("  OpenRouter API key: ").strip()

        image_base_url = "https://openrouter.ai/api/v1"
        image_api_key = api_key
        image_model = "google/gemini-2.5-flash-image"
        image_analysis_model = "google/gemini-2.5-flash"
        llm_base_url = "https://openrouter.ai/api/v1"
        llm_api_key = api_key
        llm_model = "anthropic/claude-sonnet-4"
    else:
        print()
        print("  -- Image Generation (thumbnails, style analysis) --")
        print("  Supported: OpenRouter, Google Gemini API")
        print("  Google Gemini base URL: https://generativelanguage.googleapis.com/v1beta/openai")
        image_base_url = ask("Image API base URL", default="https://openrouter.ai/api/v1", required=True)
        image_api_key = getpass.getpass("  Image API key: ").strip()
        while not image_api_key:
            print("    ^ API key is required.")
            image_api_key = getpass.getpass("  Image API key: ").strip()
        image_model = ask("Image generation model", default="google/gemini-2.5-flash-image", required=True)
        image_analysis_model = ask("Image analysis model (vision)", default="google/gemini-2.5-flash", required=True)

        print()
        print("  -- LLM Tasks (titles, descriptions, concept extraction) --")
        print("  Supported: OpenRouter (routes to Claude, GPT, etc.)")
        llm_base_url = ask("LLM API base URL", default="https://openrouter.ai/api/v1", required=True)
        llm_api_key = getpass.getpass("  LLM API key: ").strip()
        while not llm_api_key:
            print("    ^ API key is required.")
            llm_api_key = getpass.getpass("  LLM API key: ").strip()
        llm_model = ask("LLM model", default="anthropic/claude-sonnet-4", required=True)

    print()
    print("  -- Modal Deployment --")
    print("  Find your workspace name at: https://modal.com/settings")
    print("  It's the prefix before '--' in your Modal endpoint URLs.")
    modal_workspace = ask("Modal workspace name", required=True)

    # -------------------------------------------------------------------------
    # Step 2: Channel Configuration
    # -------------------------------------------------------------------------
    print()
    print("-" * 60)
    print("  STEP 2: Channel Configuration")
    print("-" * 60)
    print()

    channel_name = ask("Channel name", required=True)
    founder_name = ask("Founder / host name", required=True)
    founder_appearance = ask(
        "Founder appearance for thumbnails (e.g. 'short brown hair, glasses, clean-shaven')",
        required=True,
    )
    channel_niche = ask("Channel niche (e.g. 'AI consulting, B2B automation')", required=True)
    target_audience = ask("Target audience (e.g. 'B2B founders, CEOs')", required=True)
    default_language = ask("Default language", default="English")

    print()
    print("  -- Online Presence (optional, press Enter to skip) --")
    website = ask("Website URL")
    linkedin = ask("LinkedIn URL")
    instagram = ask("Instagram URL")
    x_twitter = ask("X / Twitter URL")
    hashtags_raw = ask("Brand hashtags (comma-separated, e.g. #AI, #marketing)")
    support_email = ask("Support email")

    # Parse hashtags
    if hashtags_raw:
        hashtags = [h.strip() for h in hashtags_raw.split(",") if h.strip()]
    else:
        hashtags = []

    # CTA boilerplate
    print()
    cta_choice = ask_choice(
        "CTA boilerplate (appended to every video description):",
        [
            "Auto-generate a default CTA from your info above",
            "Type a custom CTA now",
        ],
    )

    info_for_cta = {
        "channel_niche": channel_niche,
        "website": website,
        "linkedin": linkedin,
        "instagram": instagram,
        "x_twitter": x_twitter,
        "brand_hashtags": " ".join(hashtags),
        "support_email": support_email,
    }

    if "Auto-generate" in cta_choice:
        cta_boilerplate = generate_default_cta(info_for_cta)
        print()
        print("  Generated CTA preview:")
        for line in cta_boilerplate.split("\n"):
            print(f"    {line}")
        print()
    else:
        print()
        cta_boilerplate = ask_multiline("Enter your CTA boilerplate:")

    # -------------------------------------------------------------------------
    # Step 3: Generate config.py
    # -------------------------------------------------------------------------
    print()
    print("-" * 60)
    print("  STEP 3: Generating files...")
    print("-" * 60)

    if check_file_exists(CONFIG_PATH, "config.py"):
        # Read template
        with open(TEMPLATE_PATH, "r", encoding="utf-8") as f:
            template = f.read()

        # Format hashtags as Python list items
        hashtags_str = ", ".join(f'"{h}"' for h in hashtags)

        # Escape triple-quotes in CTA if any
        cta_safe = cta_boilerplate.replace('"""', '\\"\\"\\"')

        config_content = template
        config_content = config_content.replace("{{CHANNEL_NAME}}", channel_name)
        config_content = config_content.replace("{{FOUNDER_NAME}}", founder_name)
        config_content = config_content.replace("{{FOUNDER_APPEARANCE}}", founder_appearance)
        config_content = config_content.replace("{{CHANNEL_NICHE}}", channel_niche)
        config_content = config_content.replace("{{TARGET_AUDIENCE}}", target_audience)
        config_content = config_content.replace("{{DEFAULT_LANGUAGE}}", default_language)
        config_content = config_content.replace("{{WEBSITE}}", website)
        config_content = config_content.replace("{{LINKEDIN}}", linkedin)
        config_content = config_content.replace("{{INSTAGRAM}}", instagram)
        config_content = config_content.replace("{{X_TWITTER}}", x_twitter)
        config_content = config_content.replace("{{BRAND_HASHTAGS}}", hashtags_str)
        config_content = config_content.replace("{{SUPPORT_EMAIL}}", support_email)
        config_content = config_content.replace("{{CTA_BOILERPLATE}}", cta_safe)

        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            f.write(config_content)

        print(f"  Created: config.py")

    # -------------------------------------------------------------------------
    # Step 4: Generate .env
    # -------------------------------------------------------------------------
    if check_file_exists(ENV_PATH, ".env"):
        env_content = f"""# Generated by setup.py

# Image generation (thumbnails, style analysis)
IMAGE_API_BASE_URL={image_base_url}
IMAGE_API_KEY={image_api_key}
IMAGE_MODEL={image_model}
IMAGE_ANALYSIS_MODEL={image_analysis_model}

# LLM tasks (title, description, concept extraction)
LLM_API_BASE_URL={llm_base_url}
LLM_API_KEY={llm_api_key}
LLM_MODEL={llm_model}

# Modal workspace
MODAL_WORKSPACE={modal_workspace}
"""
        with open(ENV_PATH, "w", encoding="utf-8") as f:
            f.write(env_content)

        print(f"  Created: .env")

    # -------------------------------------------------------------------------
    # Step 5: Next steps
    # -------------------------------------------------------------------------
    print()
    print("=" * 60)
    print("  Setup complete! Here's what to do next:")
    print("=" * 60)
    print()
    print("  1. Add your thumbnails")
    print("     Drop 10-20 of your best-performing thumbnails into:")
    print(f"       {os.path.join(BASE_DIR, 'knowledge_base')}")
    print()
    print("     Add 2-3 photos of the founder/host into:")
    print(f"       {os.path.join(BASE_DIR, 'knowledge_base', 'founder')}")
    print()
    print("     (Optional) Sort by language into thumbnails_en/ and thumbnails_de/")
    print()
    print("  2. Build your style profile")
    print("     python execution/build_style_profile.py")
    print()
    print("  3. Create your Modal secret")
    print("     Run this command (replace values with your actual keys):")
    print()

    # Build the modal secret command
    secret_vars = [
        f"IMAGE_API_BASE_URL={image_base_url}",
        f"IMAGE_API_KEY={image_api_key}",
        f"IMAGE_MODEL={image_model}",
        f"IMAGE_ANALYSIS_MODEL={image_analysis_model}",
        f"LLM_API_BASE_URL={llm_base_url}",
        f"LLM_API_KEY={llm_api_key}",
        f"LLM_MODEL={llm_model}",
        f"MODAL_WORKSPACE={modal_workspace}",
    ]
    print("     modal secret create openrouter-api-key \\")
    for i, var in enumerate(secret_vars):
        # Mask API keys in display
        key, val = var.split("=", 1)
        if "API_KEY" in key and len(val) > 8:
            display_val = val[:4] + "..." + val[-4:]
        else:
            display_val = val
        end = " \\" if i < len(secret_vars) - 1 else ""
        print(f"       {key}={display_val}{end}")

    print()
    print("  4. Deploy")
    print("     modal deploy app.py")
    print()
    print("  5. Test it")
    print("     Send a POST to your /process_transcript endpoint with:")
    print('     {"transcript": "your video transcript here"}')
    print()
    print("-" * 60)
    print("  Happy creating! Re-run 'python setup.py' anytime to update.")
    print("-" * 60)
    print()


if __name__ == "__main__":
    main()
