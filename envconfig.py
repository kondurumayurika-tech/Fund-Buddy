"""Load the local ``.env`` file into ``os.environ``.

FastAPI and the CLI both call this at startup. Real environment variables take
precedence, so a deployment can override the file without editing it.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
ENV_PATH = ROOT / ".env"


def load_env() -> None:
    """Populate missing environment variables from ``.env``."""
    load_dotenv(ENV_PATH, override=False)


def configured() -> bool:
    """Whether a non-placeholder Groq key is available."""
    load_env()
    key = os.getenv("GROQ_API_KEY", "").strip()
    return bool(key) and "PASTE_YOUR" not in key.upper()
