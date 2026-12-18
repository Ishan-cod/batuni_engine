import os
from pathlib import Path

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI


# Load backend .env for local development.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


GOOGLE_API_KEY = (
    os.getenv("GOOGLE_API_KEY")
    or os.getenv("GEMINI_API_KEY")
)

if not GOOGLE_API_KEY:
    raise RuntimeError(
        "GOOGLE_API_KEY or GEMINI_API_KEY is missing"
    )


PREPARATION_MODEL = os.getenv(
    "GEMINI_PREPARATION_MODEL",
    "gemini-3.8-flash",
)


preparation_llm = ChatGoogleGenerativeAI(
    model=PREPARATION_MODEL,
    api_key=GOOGLE_API_KEY,
    temperature=0,
    max_retries=2,
    timeout=90,
)