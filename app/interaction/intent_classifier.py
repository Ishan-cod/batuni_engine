from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)

# from app.llm import llm
from app.interaction.schemas import IntentClassification
from pathlib import Path
import os
from langchain_groq import ChatGroq



classifier_model = ChatGroq(
    model=os.getenv(
        "GROQ_CLASSIFIER_MODEL",
        "openai/gpt-oss-20b",
    ),
    temperature=0,
    streaming=False,
    max_retries=2,
)

classifier_llm = classifier_model.with_structured_output(
    IntentClassification,
    method="json_schema",
    strict=True,
)


system_prompt_path = Path("app/prompts/intent_classification_prompt.txt")
SYSTEM_PROMPT = system_prompt_path.read_text(encoding="utf-8")

def intent_classifier_node(state: dict) -> dict:

    if state.get("event_type") != "candidate_message":
        raise ValueError(
            "Intent Classifier only accepts candidate messages."
        )

    message = state.get(
        "candidate_message", ""
    ).strip()

    if not message:
        raise ValueError(
            "Candidate message cannot be empty."
        )

    question = state.get("selected_question", {})

    question_title = question.get("title", "Unknown question")

    awaiting_confirmation = state.get("awaiting_end_confirmation", False)

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),

        HumanMessage(
            content=f"""
            CURRENT QUESTION:
            {question_title}

            AWAITING END CONFIRMATION:
            {awaiting_confirmation}

            CANDIDATE MESSAGE:
            {message}
            """
        )
    ]

    result = classifier_llm.invoke(messages)

    print(
        f"\nCandidate intent: {result.intent}",
        flush=True
    )

    updates = {
        "last_intent": result.intent
    }

    # A substantive response other than confirmation or
    # cancellation closes the pending confirmation request.
    if (
        awaiting_confirmation
        and result.intent not in {
            "confirm_end_interview",
            "cancel_end_interview"
        }
    ):
        updates["awaiting_end_confirmation"] = False

    return updates