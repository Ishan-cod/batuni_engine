
from langgraph.checkpoint.memory import InMemorySaver

from app.interaction.graph import build_interaction_graph


# Judge0 is not used in this test.
class UnusedJudge0Client:

    def execute_testcases(self, *args, **kwargs):
        raise AssertionError(
            "Judge0 should not be called in this test"
        )


def create_initial_state():

    return {
        "event_type": "candidate_message",

        "selected_question": {
            "question_id": "test-question",
            "title": "Longest Subarray With Sum K",
            "statement": "Find the longest subarray with sum K.",
            "constraints": ["1 <= N <= 100000"],
            "topics": ["arrays", "prefix-sum"],
            "difficulty": "medium",
        },

        "interview_plan": {
            "primary_dsa_topic": "Arrays & Hash Maps",
            "assessment_targets": [
                "coding",
                "technical_discussion"
            ],
            "evaluation_dimensions": [
                "problem_solving",
                "coding_correctness",
                "complexity_analysis",
                "communication"
            ]
        },

        "role_analysis": {
            "required_skills": ["C++", "DSA"],
            "preferred_skills": [],
            "responsibilities": [],
            "technical_domains": []
        },

        "candidate_message": "I want to end the interview.",

        "conversation_history": [],
        "submission_history": [],

        "awaiting_end_confirmation": False,
        "interview_completed": False,
    }


def test_confirm_end_interview(graph):

    config = {
        "configurable": {
            "thread_id": "confirm-end-test"
        }
    }

    # TURN 1: Candidate requests termination.
    first = graph.invoke(
        create_initial_state(),
        config=config
    )

    assert first["interaction_status"] == "awaiting_end_confirmation"
    assert first["awaiting_end_confirmation"] is True

    print("\nCONFIRMATION REQUEST:")
    print(first["assistant_response"])

    # TURN 2: Candidate confirms.
    second = graph.invoke(
        {
            "event_type": "candidate_message",
            "candidate_message": "Yes, please end the interview."
        },
        config=config
    )

    assert second["last_intent"] == "confirm_end_interview"
    assert second["interaction_status"] == "evaluation_completed"
    assert second["interview_completed"] is True
    assert second["final_evaluation_status"] == "completed"
    assert second["final_evaluation"]

    print("\nFINAL EVALUATION:")
    print(second["final_evaluation"])

    print("\nConfirm termination flow passed!")


def test_cancel_end_interview(graph):

    config = {
        "configurable": {
            "thread_id": "cancel-end-test"
        }
    }

    # TURN 1: Candidate requests termination.
    first = graph.invoke(
        create_initial_state(),
        config=config
    )

    assert first["awaiting_end_confirmation"] is True

    # TURN 2: Candidate declines.
    second = graph.invoke(
        {
            "event_type": "candidate_message",
            "candidate_message": "No, let's continue."
        },
        config=config
    )

    assert second["last_intent"] == "cancel_end_interview"
    assert second["awaiting_end_confirmation"] is False
    assert second["interaction_status"] == "response_ready"
    assert second.get("interview_completed") is not True

    print("\nCANCELLATION RESPONSE:")
    print(second["assistant_response"])

    print("\nCancel termination flow passed!")


if __name__ == "__main__":

    graph = build_interaction_graph(
        checkpointer=InMemorySaver(),
        judge0_client=UnusedJudge0Client()
    )

    test_confirm_end_interview(graph)
    test_cancel_end_interview(graph)

    print("\nAll interview termination integration tests passed!")
