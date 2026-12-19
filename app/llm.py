from langchain_groq import ChatGroq


# ----------------------------------
# GROQ LLM CONFIGURATION
# ----------------------------------

LLM_MODEL_ID = "openai/gpt-oss-20b"

LLM_TEMPERATURE = 0.6
LLM_MAX_TOKENS = 2048

# GPT-OSS supports: low, medium, high
LLM_REASONING_EFFORT = "low"


# ----------------------------------
# SHARED LLM INSTANCE
# ----------------------------------

llm = ChatGroq(
    model=LLM_MODEL_ID,
    temperature=LLM_TEMPERATURE,
    max_tokens=LLM_MAX_TOKENS,
    reasoning_effort=LLM_REASONING_EFFORT,
    reasoning_format="hidden",
    max_retries=2,
)