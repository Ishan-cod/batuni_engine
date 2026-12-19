
import json

from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)
from pathlib import Path

from app.llm import llm
from app.llm_resilience import invoke_text_or_fallback

system_prompt_path = Path("app/prompts/question_clarification_prompt.txt")
SYSTEM_PROMPT = system_prompt_path.read_text(encoding="utf-8")


def clarification_agent_node(state: dict) -> dict:

    question = state.get("selected_question")

    if not question:
        raise ValueError(
            "Selected question is missing"
        )

    candidate_message = state.get(
        "candidate_message", ""
    ).strip()

    if not candidate_message:
        raise ValueError(
            "Candidate message is missing"
        )

    # Construct a safe, candidate-visible question context.
    question_context = {
        "title": question.get("title"),
        "statement": question.get("statement"),
        "input_format": question.get("input_format"),
        "output_format": question.get("output_format"),
        "constraints": question.get("constraints", []),
        "examples": [
            {
                "input": example.get("input"),
                "output": example.get("output"),
                "explanation": example.get("explanation")
            }
            for example in question.get("examples", [])
        ]
    }

    conversation_history = state.get(
        "conversation_history", []
    )

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),

        HumanMessage(
            content=f"""
            CODING PROBLEM:

            {json.dumps(
                question_context,
                indent=2,
                ensure_ascii=False
            )}

            RECENT CONVERSATION:

            {json.dumps(
                conversation_history[-6:],
                indent=2,
                ensure_ascii=False
            )}

            CANDIDATE'S LATEST MESSAGE:

            {candidate_message}

            Provide a clear clarification.
            """
        )
    ]

    answer = invoke_text_or_fallback(
        llm,
        messages,
        node_name="Clarification Agent",
        fallback=(
            "I couldn't generate a clarification right now. The problem "
            "statement remains available in the problem panel; tell me which "
            "specific part is unclear and we can continue."
        ),
    )
    generated = not answer.startswith("I couldn't generate a clarification")

    # Maintain interview conversation.
    updated_history = list(conversation_history)

    updated_history.append({
        "role": "candidate",
        "type": "candidate_message",
        "content": candidate_message
    })

    updated_history.append({
        "role": "assistant",
        "type": "clarification",
        "content": answer
    })

    print(
        "\nClarification generated.",
        flush=True
    )

    return {
        "assistant_response": answer,
        "conversation_history": updated_history,
        "interaction_status": "response_ready",
        "llm_fallback_used": not generated,
    }
