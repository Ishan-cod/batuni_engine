from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)
from app.llm import llm
from app.llm_resilience import invoke_text_or_fallback
from pathlib import Path


MAX_HINT_LEVEL = 3


system_prompt_path = Path("app/prompts/hint_agent_prompt.txt")
SYSTEM_PROMPT = system_prompt_path.read_text(encoding="utf-8")


def hint_agent_node(state: dict) -> dict:

    question = state.get("selected_question")

    if not question:
        raise ValueError("Selected question is missing")

    candidate_message = state.get(
        "candidate_message", ""
    ).strip()

    if not candidate_message:
        raise ValueError("Candidate message is missing")

    # Determine progressive hint level
    current_level = state.get("hint_level", 0)

    next_level = min(
        current_level + 1,
        MAX_HINT_LEVEL
    )

    # Internal question information
    statement = question.get("statement", "")

    expected_approach = question.get(
        "expected_approach", ""
    )

    candidate_code = state.get(
        "current_code", ""
    )

    conversation_history = state.get(
        "conversation_history", []
    )

    previous_hints = [
        item["content"]
        for item in conversation_history
        if item.get("type") == "hint"
    ]

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),

        HumanMessage(
            content=f"""
            PROBLEM:

            {statement}

            INTERNAL INTENDED APPROACH:

            {expected_approach}

            CANDIDATE'S CURRENT CODE:

            {candidate_code or "No code submitted yet."}

            PREVIOUS HINTS:

            {previous_hints}

            CANDIDATE'S LATEST MESSAGE:

            {candidate_message}

            REQUIRED HINT LEVEL:

            {next_level}

            Generate one useful hint at the requested level.
            """
        )
    ]

    # Model failure must not interrupt the interview. Keep the hint level
    # unchanged when the model could not actually produce a hint.
    hint = invoke_text_or_fallback(
        llm,
        messages,
        node_name="Hint Agent",
        fallback=(
            "I couldn't generate a tailored hint just now. Try explaining "
            "what you have considered so far, and we can continue from there."
        ),
    )
    generated = not hint.startswith("I couldn't generate a tailored hint")

    # Update interview conversation
    updated_history = list(conversation_history)

    updated_history.append({
        "role": "candidate",
        "type": "candidate_message",
        "content": candidate_message
    })

    updated_history.append({
        "role": "assistant",
        "type": "hint",
        "hint_level": next_level,
        "content": hint
    })

    print(
        f"\nHint generated at level {next_level}",
        flush=True
    )

    return {
        "assistant_response": hint,

        "hint_level": next_level if generated else current_level,

        "hints_used": state.get("hints_used", 0) + (1 if generated else 0),

        "conversation_history": updated_history,

        "interaction_status": "response_ready",
        "llm_fallback_used": not generated,
    }
