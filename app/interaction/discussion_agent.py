from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)
from app.llm import llm
from app.llm_resilience import invoke_text_or_fallback
from pathlib import Path


system_prompt_path = Path("app/prompts/discussion_agent_prompt.txt")
SYSTEM_PROMPT = system_prompt_path.read_text(encoding="utf-8")


def discussion_agent_node(state: dict) -> dict:

    question = state.get("selected_question")

    if not question:
        raise ValueError("Selected question is missing")

    candidate_message = state.get(
        "candidate_message", ""
    ).strip()

    if not candidate_message:
        raise ValueError("Candidate message is empty")

    intent = state.get("last_intent")

    allowed_intents = {
        "approach_discussion",
        "code_discussion",
        "complexity_question"
    }

    if intent not in allowed_intents:
        raise ValueError(
            f"Unsupported discussion intent: {intent}"
        )

    # Only candidate-visible question information.
    question_context = {
        "title": question.get("title"),
        "statement": question.get("statement"),
        "constraints": question.get("constraints", []),

        # Internal interviewer context only.
        "expected_approach": question.get("expected_approach"),
        "expected_complexity": question.get("expected_complexity"),
    }

    current_code = state.get(
        "current_code", ""
    )

    language = state.get(
        "language", "unknown"
    )

    conversation_history = state.get(
        "conversation_history", []
    )

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),

        HumanMessage(
            content=f"""
            DISCUSSION TYPE:

            {intent}

            CODING PROBLEM:

            {question_context}

            PROGRAMMING LANGUAGE:

            {language}

            CANDIDATE'S CURRENT CODE:

            {current_code or "No code available yet."}

            RECENT CONVERSATION:

            {conversation_history[-8:]}

            CANDIDATE'S LATEST MESSAGE:

            {candidate_message}

            Respond as a technical interviewer.
            """
        )
    ]

    answer = invoke_text_or_fallback(
        llm,
        messages,
        node_name="Discussion Agent",
        fallback=(
            "I couldn't generate a discussion response just now, but your "
            "message has been recorded. Please continue by describing your "
            "approach or the part you want to examine."
        ),
    )
    generated = not answer.startswith("I couldn't generate a discussion response")

    # Update conversation history.
    updated_history = list(conversation_history)

    updated_history.append({
        "role": "candidate",
        "type": "candidate_message",
        "content": candidate_message
    })

    updated_history.append({
        "role": "assistant",
        "type": "discussion",
        "intent": intent,
        "content": answer
    })

    print(
        f"\nDiscussion Agent handled: {intent}",
        flush=True
    )

    return {
        "assistant_response": answer,
        "conversation_history": updated_history,
        "interaction_status": "response_ready",
        "llm_fallback_used": not generated,
    }
