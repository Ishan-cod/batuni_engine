import json
from pathlib import Path

from langchain_core.messages import SystemMessage, HumanMessage

from app.llm import llm
from app.llm_resilience import invoke_text_or_fallback


system_prompt_path = Path(
    "app/prompts/submission_feedback_agent_prompt.txt"
)

SYSTEM_PROMPT = system_prompt_path.read_text(
    encoding="utf-8"
)


def submission_feedback_agent_node(state: dict) -> dict:

    # -----------------------------------
    # VALIDATE INPUT
    # -----------------------------------

    if state.get("event_type") != "code_submitted":
        raise ValueError(
            "Submission Feedback Agent requires code_submitted event"
        )

    question = state.get("selected_question")

    if not question:
        raise ValueError("Selected question is missing")

    result = state.get("candidate_visible_result")

    if not result:
        raise ValueError("Candidate-visible result is missing")

    outcome = result.get("outcome")

    if not outcome:
        raise ValueError("Submission outcome is missing")

    # -----------------------------------
    # BUILD PUBLIC QUESTION CONTEXT
    # -----------------------------------

    # Explicit allowlist: never pass the complete question document.
    question_context = {
        "title": question.get("title"),
        "statement": question.get("statement"),
        "constraints": question.get("constraints", []),
        "examples": question.get("examples", []),
    }

    # -----------------------------------
    # BUILD SUBMISSION CONTEXT
    # -----------------------------------

    language = state.get("language", "unknown")

    current_code = state.get("current_code", "")

    # Only candidate-visible information is supplied.
    submission_context = {
        "outcome": result.get("outcome"),
        "tests_total": result.get("tests_total"),
        "tests_passed": result.get("tests_passed"),
        "tests_failed": result.get("tests_failed"),
        "feedback": result.get("feedback"),
        "public_diagnostics": result.get(
            "public_diagnostics", []
        ),
    }

    conversation_history = state.get(
        "conversation_history", []
    )

    # -----------------------------------
    # GENERATE INTERVIEWER RESPONSE
    # -----------------------------------

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),

        HumanMessage(
            content=f"""
            CODING PROBLEM:

            {json.dumps(question_context, indent=2)}

            PROGRAMMING LANGUAGE:

            {language}

            CANDIDATE'S SUBMITTED CODE:

            {current_code or "No code available."}

            EXECUTION RESULT:

            {json.dumps(submission_context, indent=2)}

            RECENT CONVERSATION:

            {json.dumps(conversation_history[-8:], indent=2)}

            Generate the next interviewer response.
            """
        )
    ]

    # Judge0's result is authoritative. If the LLM is unavailable, use its
    # deterministic public feedback rather than failing the submission flow.
    answer = invoke_text_or_fallback(
        llm,
        messages,
        node_name="Submission Feedback Agent",
        fallback=(
            result.get("feedback")
            or f"Your submission result is {outcome.replace('_', ' ')}. "
               "The execution result has been recorded; you may review your "
               "code and submit another attempt."
        ),
    )
    generated = answer != (result.get("feedback") or "")

    # -----------------------------------
    # UPDATE CONVERSATION HISTORY
    # -----------------------------------

    updated_history = list(conversation_history)

    updated_history.append({
        "role": "candidate",
        "type": "code_submission",
        "language": language,
        "content": f"Submitted code in {language}."
    })

    updated_history.append({
        "role": "assistant",
        "type": "submission_feedback",
        "outcome": outcome,
        "content": answer
    })

    print(
        f"\nSubmission Feedback Agent handled: {outcome}",
        flush=True
    )

    return {
        "assistant_response": answer,
        "conversation_history": updated_history,
        "interaction_status": "response_ready",
        "llm_fallback_used": not generated,
    }
