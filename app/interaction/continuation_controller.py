def continuation_controller_node(state: dict) -> dict:

    if state.get("last_intent") != "next_question_request":
        raise ValueError(
            "Continuation Controller requires next_question_request"
        )

    candidate_message = state.get(
        "candidate_message", ""
    ).strip()

    if not candidate_message:
        raise ValueError("Candidate message is empty")

    history = list(
        state.get("conversation_history", [])
    )

    history.append({
        "role": "candidate",
        "type": "candidate_message",
        "content": candidate_message,
    })

    print(
        "\nCandidate requested the next question.",
        flush=True
    )

    return {
        "conversation_history": history,
        "interaction_status": "next_question_requested",
    }