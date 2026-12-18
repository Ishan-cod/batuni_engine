from app.interaction.final_evaluator import final_evaluator_node


def test_candidate_finishes_interview():

    state = {
        "event_type": "finish_interview",
        "end_reason": "finish_interview"
    }

    result = final_evaluator_node(state)

    assert result["interview_completed"] is True
    assert result["final_evaluation_status"] == "pending"
    assert result["interaction_status"] == "interview_ended"


def test_interview_time_expires():

    state = {
        "event_type": "time_expired",
        "end_reason": "time_expired"
    }

    result = final_evaluator_node(state)

    assert result["interview_completed"] is True
    assert result["final_evaluation_status"] == "pending"


if __name__ == "__main__":

    test_candidate_finishes_interview()
    test_interview_time_expires()

    print("Interview lifecycle tests passed!")