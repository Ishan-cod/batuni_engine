
def end_confirmation_request_node(state: dict) -> dict:

    if state.get("last_intent") != "end_interview_request":
        raise ValueError("Expected end_interview_request")

    candidate_message = state.get("candidate_message", "").strip()

    conversation_history = list(
        state.get("conversation_history", [])
    )

    answer = (
        "Are you sure you want to end this interview? "
        "You can say yes to finish or no to continue."
    )

    conversation_history.append({
        "role": "candidate",
        "type": "candidate_message",
        "content": candidate_message
    })

    conversation_history.append({
        "role": "assistant",
        "type": "end_confirmation",
        "content": answer
    })

    return {
        "awaiting_end_confirmation": True,
        "assistant_response": answer,
        "conversation_history": conversation_history,
        "interaction_status": "awaiting_end_confirmation"
    }


def end_confirmation_handler_node(state: dict) -> dict:

    if not state.get("awaiting_end_confirmation"):
        raise ValueError(
            "No end-interview confirmation is pending"
        )

    intent = state.get("last_intent")

    if intent not in {
        "confirm_end_interview",
        "cancel_end_interview"
    }:
        raise ValueError(
            f"Unsupported confirmation intent: {intent}"
        )

    candidate_message = state.get("candidate_message", "").strip()

    conversation_history = list(
        state.get("conversation_history", [])
    )

    conversation_history.append({
        "role": "candidate",
        "type": "candidate_message",
        "content": candidate_message
    })

    if intent == "confirm_end_interview":

        answer = (
            "Understood. I'll end the interview and prepare "
            "your evaluation."
        )

        conversation_history.append({
            "role": "assistant",
            "type": "end_confirmation",
            "content": answer
        })

        print("\nCandidate confirmed interview termination.", flush=True)

        return {
            "awaiting_end_confirmation": False,
            "end_reason": "finish_interview",
            "assistant_response": answer,
            "conversation_history": conversation_history,
            "interaction_status": "end_confirmed"
        }

    # Candidate declined to end the interview.
    answer = (
        "No problem! We can continue the interview. "
        "Let's pick up where we left off."
    )

    conversation_history.append({
        "role": "assistant",
        "type": "end_confirmation",
        "content": answer
    })

    print("\nCandidate cancelled interview termination.", flush=True)

    return {
        "awaiting_end_confirmation": False,
        "assistant_response": answer,
        "conversation_history": conversation_history,
        "interaction_status": "response_ready"
    }
