"""Optional preparation LLM configuration.

The API can start without the preparation provider key. Preparation nodes then
return their deterministic baseline outputs instead of failing during import.
"""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv

logger = logging.getLogger("aivue.preparation.llm")

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
PREPARATION_MODEL = os.getenv("GEMINI_PREPARATION_MODEL", "gemini-3.8-flash")

preparation_llm = None

if GOOGLE_API_KEY:
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI

        preparation_llm = ChatGoogleGenerativeAI(
            model=PREPARATION_MODEL,
            api_key=GOOGLE_API_KEY,
            temperature=0,
            max_retries=2,
            timeout=90,
        )
    except Exception:
        logger.exception(
            "Could not initialize the preparation LLM. "
            "Preparation will use deterministic fallback plans."
        )
else:
    logger.warning(
        "GOOGLE_API_KEY/GEMINI_API_KEY is not configured. "
        "Preparation will use deterministic fallback outputs."
    )
