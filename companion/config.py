"""Paths and settings shared by the core and every interface."""

import os
from pathlib import Path

from dotenv import load_dotenv

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent          # user data (.env, my-portfolio.md, briefings/) lives here
PROMPTS = PACKAGE_DIR / "prompts"
BRIEFINGS = PROJECT_ROOT / "briefings"


def load_settings() -> str | None:
    """Loads .env from the project folder. Returns an error message if the API key is missing."""
    load_dotenv(PROJECT_ROOT / ".env")
    if not os.getenv("ANTHROPIC_API_KEY"):
        return "ANTHROPIC_API_KEY is not set. Copy .env.example to .env and add your key."
    return None


def model_name() -> str | None:
    """The Claude model from .env, or None for the SDK's default."""
    return os.getenv("AGENT_MODEL") or None
