"""
utils.py
--------
Shared utility helpers.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

from dotenv import load_dotenv

logger = logging.getLogger(__name__)


def load_env(env_path: str | Path | None = None) -> None:
    """Load .env file. Uses project root by default."""
    if env_path is None:
        env_path = Path(__file__).resolve().parent.parent / ".env"
    load_dotenv(dotenv_path=str(env_path), override=True)
    logger.debug("Loaded .env from %s", env_path)


def configure_logging(level: int = logging.INFO) -> None:
    """Set up basic logging for the application."""
    logging.basicConfig(
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        level=level,
    )


def pretty_key(key: str) -> str:
    """Convert camelCase or snake_case key to a Title Case label."""
    spaced = re.sub(r"([A-Z])", r" \1", key)
    spaced = spaced.replace("_", " ")
    return spaced.strip().title()
