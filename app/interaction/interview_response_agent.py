
import json
from pathlib import Path

from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)

from app.llm import llm
from app.llm_resilience import invoke_text_or_fallback


system_prompt_path = Path(
    "app/prompts/interview_response_agent_prompt.txt"
)

SYSTEM_PROMPT = system_prompt_path.read_text(
    encoding="utf-8"
)


def interview_response_agent_node(state: dict) -> dict:

    # -----------------------------------
    # VALIDATE INPUT
    # -----------------------------------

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
        "general_question",
        "unrelated"
    }

    if intent not in allowed_intents:
        raise ValueError(
            f"Unsupported response intent: {intent}"
        )

    # -----------------------------------
    # BUILD SAFE CONTEXT
    # -----------------------------------

    question_context = {
        "title": question.get("title"),
        "statement": question.get("statement"),
        "constraints": question.get("constraints", [])
    }

    role_analysis = state.get("role_analysis", {})

    role_context = {
        "required_skills": role_analysis.get(
            "required_skills", []
        ),
        "responsibilities": role_analysis.get(
            "responsibilities", []
        ),
    }

    interview_plan = state.get("interview_plan", {})

    assessment_context = {
        "assessment_targets": interview_plan.get(
            "assessment_targets", []
        ),
        "primary_dsa_topic": interview_plan.get(
            "primary_dsa_topic"
        ),
    }

    conversation_history = state.get(
        "conversation_history", []
    )

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),

        HumanMessage(
            content=f"""
            CLASSIFIED INTENT:

            {intent}

            CURRENT CODING PROBLEM:

            {json.dumps(question_context, indent=2)}

            ROLE CONTEXT:

            {json.dumps(role_context, indent=2)}

            INTERVIEW ASSESSMENT CONTEXT:

            {json.dumps(assessment_context, indent=2)}

            RECENT CONVERSATION:

            {json.dumps(conversation_history[-8:], indent=2)}

            CANDIDATE'S LATEST MESSAGE:

            {candidate_message}

            Respond as a professional technical interviewer.
            """
        )
    ]

    # -----------------------------------
    # GENERATE RESPONSE
    # -----------------------------------

    answer = invoke_text_or_fallback(
        llm,
        messages,
        node_name="Interview Response Agent",
        fallback=(
            "I couldn't generate a response right now, but I've recorded "
            "your message. We can continue with the current interview question."
        ),
    )
    generated = not answer.startswith("I couldn't generate a response right now")

    # -----------------------------------
    # UPDATE CONVERSATION HISTORY
    # -----------------------------------

    updated_history = list(conversation_history)

    updated_history.append({
        "role": "candidate",
        "type": "candidate_message",
        "content": candidate_message
    })

    updated_history.append({
        "role": "assistant",
        "type": "interview_response",
        "intent": intent,
        "content": answer
    })

    print(
        f"\nInterview Response Agent handled: {intent}",
        flush=True
    )

    return {
        "assistant_response": answer,
        "conversation_history": updated_history,
        "interaction_status": "response_ready",
        "llm_fallback_used": not generated,
    }
