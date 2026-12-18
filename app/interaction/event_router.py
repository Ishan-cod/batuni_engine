
def event_router_node(state: dict) -> dict:

    event_type = state.get("event_type")

    allowed_events = {
        "candidate_message",
        "code_submitted",
        "finish_interview",
        "time_expired"
    }

    if event_type not in allowed_events:
        raise ValueError(
            f"Invalid interview event: {event_type}"
        )

    # A coding question must already exist.
    if event_type in {
        "candidate_message",
        "code_submitted"
    }:

        if not state.get("selected_question"):
            raise ValueError(
                "No selected question found for this interview."
            )

    # Validate candidate message
    if event_type == "candidate_message":

        message = state.get(
            "candidate_message", ""
        ).strip()

        if not message:
            raise ValueError(
                "Candidate message cannot be empty."
            )

    # Validate code submission
    elif event_type == "code_submitted":

        code = state.get("current_code", "").strip()
        language = state.get("language", "").strip()

        if not code:
            raise ValueError(
                "Submitted code cannot be empty."
            )

        if not language:
            raise ValueError(
                "Programming language is required."
            )

    # Determine routing destination
    routes = {
        "candidate_message": "intent_classifier",
        "code_submitted": "judge0_runner",
        "finish_interview": "final_evaluator",
        "time_expired": "final_evaluator"
    }

    route = routes[event_type]

    print(
        f"\nIncoming event: {event_type}",
        flush=True
    )

    print(
        f"Routing to: {route}",
        flush=True
    )

    return {
        "event_route": route,
        "interaction_status": "event_received",

        "end_reason": (
            event_type
            if event_type in {
                "finish_interview",
                "time_expired"
            }
            else state.get("end_reason")
        )
    }
