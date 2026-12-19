import logging
import os
import re
from pathlib import Path

from langchain_core.messages import SystemMessage, HumanMessage
from langchain_groq import ChatGroq

from app.interaction.schemas import IntentClassification
from app.llm_resilience import invoke_structured_or_none, make_structured_runnable

logger = logging.getLogger("aivue.intent_classifier")

try:
    classifier_model = ChatGroq(
        model=os.getenv("GROQ_CLASSIFIER_MODEL", "openai/gpt-oss-20b"),
        temperature=0,
        streaming=False,
        reasoning_effort="low",
        reasoning_format="hidden",
        max_retries=2,
        timeout=30,
    )
except Exception:
    logger.exception("Could not initialize the intent classifier model; using rules.")
    classifier_model = None

classifier_llm = make_structured_runnable(
    classifier_model,
    IntentClassification,
    node_name="Intent Classifier",
    method="json_schema",
    strict=True,
)

system_prompt_path = Path("app/prompts/intent_classification_prompt.txt")
SYSTEM_PROMPT = system_prompt_path.read_text(encoding="utf-8")


def _fallback_intent(message: str, awaiting_confirmation: bool) -> str:
    """Conservative deterministic routing when the classifier is unavailable."""
    text = re.sub(r"\s+", " ", message.lower()).strip()

    if awaiting_confirmation:
        if re.search(r"\b(yes|yeah|yep|sure|confirm|end it|finish it|go ahead)\b", text):
            return "confirm_end_interview"
        if re.search(r"\b(no|nope|not yet|cancel|continue|keep going)\b", text):
            return "cancel_end_interview"

    if re.search(r"\b(end|finish|stop|terminate|wrap up)\b.{0,30}\b(interview|session)\b|\b(end it here|finish now|end the session)\b", text):
        return "end_interview_request"

    if re.search(r"\b(next question|move to next|skip this question|another question)\b", text):
        return "next_question_request"

    if re.search(r"\b(complexity|time complexity|space complexity|big o|\bo\(n|optimise|optimize)\b", text):
        return "complexity_question"

    if re.search(r"\b(hint|clue|help me start|give me a nudge)\b", text):
        return "hint_request"

    if re.search(r"\b(repeat|say that again|read the question again)\b", text):
        return "repeat_question"

    if re.search(r"\b(meaning|constraint|input format|output format|example|clarify|rephrase|what does)\b", text):
        return "problem_clarification"

    if re.search(r"\b(code|compile|compiler|implementation|bug|error|syntax|variable)\b", text):
        return "code_discussion"

    if re.search(r"\b(approach|algorithm|solve|solution|strategy|logic|data structure)\b", text):
        return "approach_discussion"

    return "general_question"


def intent_classifier_node(state: dict) -> dict:
    if state.get("event_type") != "candidate_message":
        raise ValueError("Intent Classifier only accepts candidate messages.")

    message = state.get("candidate_message", "").strip()
    if not message:
        raise ValueError("Candidate message cannot be empty.")

    question = state.get("selected_question", {})
    question_title = question.get("title", "Unknown question")
    awaiting_confirmation = state.get("awaiting_end_confirmation", False)

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=f"""
CURRENT QUESTION:
{question_title}

AWAITING END CONFIRMATION:
{awaiting_confirmation}

CANDIDATE MESSAGE:
{message}
"""),
    ]

    result = invoke_structured_or_none(
        classifier_llm,
        messages,
        node_name="Intent Classifier",
    )

    # Structured adapters may return either a Pydantic object or a dict.
    # Validate both; if validation fails, use deterministic intent routing.
    if isinstance(result, dict):
        try:
            result = IntentClassification.model_validate(result)
        except Exception:
            result = None

    if not isinstance(result, IntentClassification):
        result = None

    fallback_used = result is None
    if fallback_used:
        intent = _fallback_intent(message, awaiting_confirmation)
        print(f"Intent classifier fallback selected: {intent}", flush=True)
    else:
        intent = result.intent
        print(f"\nCandidate intent: {intent}", flush=True)

    updates = {
        "last_intent": intent,
        "llm_fallback_used": fallback_used,
    }

    if awaiting_confirmation and intent not in {
        "confirm_end_interview",
        "cancel_end_interview",
    }:
        updates["awaiting_end_confirmation"] = False

    return updates
