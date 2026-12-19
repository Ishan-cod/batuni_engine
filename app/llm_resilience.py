"""Fail-soft helpers for LLM-generated content.

Only recoverable model/provider/output failures are softened. Invalid state,
missing required records, database errors, and deterministic execution errors
are intentionally allowed to raise so real application defects are visible.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

logger = logging.getLogger("aivue.llm_resilience")


def content_to_text(content: Any) -> str:
    """Extract text from common LangChain AIMessage content formats."""
    if isinstance(content, str):
        return content.strip()

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "\n".join(part.strip() for part in parts if part.strip())

    return ""


def invoke_text_or_fallback(
    model: Any,
    messages: list[Any],
    *,
    node_name: str,
    fallback: str | Callable[[Exception | None], str],
) -> str:
    """Invoke a text model; return a deterministic fallback on failure/empty output."""
    failure: Exception | None = None

    try:
        if model is None:
            raise RuntimeError("LLM is not configured")

        response = model.invoke(messages)
        text = content_to_text(getattr(response, "content", None))
        if text:
            return text

        logger.warning("%s returned empty content; using fallback.", node_name)
    except Exception as exc:  # provider, timeout, response-format, or empty-client failures
        failure = exc
        logger.exception(
            "%s LLM call failed; using fallback (%s).",
            node_name,
            type(exc).__name__,
        )

    try:
        fallback_text = fallback(failure) if callable(fallback) else fallback
    except Exception:
        logger.exception("%s fallback itself failed.", node_name)
        fallback_text = "I couldn't generate a response just now. Your input has been recorded; please continue."

    if not isinstance(fallback_text, str) or not fallback_text.strip():
        return "I couldn't generate a response just now. Your input has been recorded; please continue."

    return fallback_text.strip()


def invoke_structured_or_none(
    runnable: Any,
    messages: list[Any],
    *,
    node_name: str,
) -> Any | None:
    """Invoke a structured model; return None when generation/validation fails."""
    if runnable is None:
        logger.warning("%s has no configured LLM; using node fallback.", node_name)
        return None

    try:
        result = runnable.invoke(messages)
        if result is None:
            logger.warning("%s returned no structured result.", node_name)
            return None
        return result
    except Exception as exc:
        logger.exception(
            "%s structured LLM call failed; using node fallback (%s).",
            node_name,
            type(exc).__name__,
        )
        return None


def make_structured_runnable(
    model: Any,
    schema: Any,
    *,
    node_name: str,
    **kwargs: Any,
) -> Any | None:
    """Build a structured-output runnable without making app startup depend on it."""
    if model is None:
        logger.warning("%s has no configured LLM; node fallback will be used.", node_name)
        return None

    try:
        return model.with_structured_output(schema, **kwargs)
    except Exception as exc:
        logger.exception(
            "%s structured-output setup failed; node fallback will be used (%s).",
            node_name,
            type(exc).__name__,
        )
        return None
