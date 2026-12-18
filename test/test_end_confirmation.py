
from app.interaction.end_confirmation import (
    end_confirmation_request_node,
    end_confirmation_handler_node,
)


def test_confirmation_request():

    state = {
        "last_intent": "end_interview_request",
        "candidate_message": "I want to end the interview.",
        "conversation_history": []
    }

    result = end_confirmation_request_node(state)

    assert result["awaiting_end_confirmation"] is True
    assert result["interaction_status"] == "awaiting_end_confirmation"
    assert result["assistant_response"]
    assert len(result["conversation_history"]) == 2

    print("Confirmation request test passed!")


def test_confirm_end():

    request_state = {
        "last_intent": "end_interview_request",
        "candidate_message": "I want to finish.",
        "conversation_history": []
    }

    request_result = end_confirmation_request_node(request_state)

    state = {
        **request_state,
        **request_result,
        "last_intent": "confirm_end_interview",
        "candidate_message": "Yes, finish the interview."
    }

    result = end_confirmation_handler_node(state)

    assert result["awaiting_end_confirmation"] is False
    assert result["end_reason"] == "finish_interview"
    assert result["interaction_status"] == "end_confirmed"

    print("Confirm termination test passed!")


def test_cancel_end():

    request_state = {
        "last_intent": "end_interview_request",
        "candidate_message": "I want to stop.",
        "conversation_history": []
    }

    request_result = end_confirmation_request_node(request_state)

    state = {
        **request_state,
        **request_result,
        "last_intent": "cancel_end_interview",
        "candidate_message": "No, let's continue."
    }

    result = end_confirmation_handler_node(state)

    assert result["awaiting_end_confirmation"] is False
    assert "end_reason" not in result
    assert result["interaction_status"] == "response_ready"

    print("Cancel termination test passed!")


if __name__ == "__main__":

    test_confirmation_request()
    test_confirm_end()
    test_cancel_end()

    print("\nAll end confirmation tests passed!")
