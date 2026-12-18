from langchain_ollama import ChatOllama
from langchain_groq import ChatGroq


# LLM_MODEL_ID = "qwen2.5:7b"
# LLM_TEMPERATURE = 0.7
# LLM_NUM_CTX = 8192
# LLM_REASONING = False

LLM_MODEL_ID = "qwen/qwen3.8-27b"
LLM_TEMPERATURE = 0.7
LLM_MAX_TOKENS = 1024
LLM_REASONING = False


# llm = ChatOllama(
#     model=LLM_MODEL_ID,
#     temperature=LLM_TEMPERATURE,
#     num_ctx=LLM_NUM_CTX,
#     reasoning=LLM_REASONING,
# )

llm = ChatGroq(
    model=LLM_MODEL_ID,
    temperature=LLM_TEMPERATURE,
    max_tokens=LLM_MAX_TOKENS,
    reasoning_effort="none" if not LLM_REASONING else "low",
    reasoning_format="hidden",
    max_retries=2,
)


