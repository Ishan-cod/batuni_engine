
from app.interaction.interview_response_agent import (
    interview_response_agent_node
)


def run_test(intent, candidate_message):

    state = {
        "last_intent": intent,

        "candidate_message": candidate_message,

        "selected_question": {
            "title": "Longest Subarray With Sum K",
            "statement": (
                "Find the longest subarray whose sum equals K."
            ),
            "constraints": [
                "1 <= N <= 100000"
            ]
        },

        "role_analysis": {
            "required_skills": [
                "C++",
                "Data Structures",
                "Algorithms"
            ],
            "responsibilities": [
                "Develop efficient software solutions"
            ]
        },

        "interview_plan": {
            "primary_dsa_topic": "Arrays & Hash Maps",
            "assessment_targets": [
                "coding",
                "technical_discussion"
            ]
        },

        "conversation_history": []
    }

    result = interview_response_agent_node(state)

    print(f"\nINTENT: {intent}")
    print("CANDIDATE:", candidate_message)

    print("\nINTERVIEWER:")
    print(result["assistant_response"])

    assert result["assistant_response"]

    assert result["interaction_status"] == "response_ready"

    history = result["conversation_history"]

    assert len(history) == 2

    assert history[-1]["type"] == "interview_response"

    assert history[-1]["intent"] == intent

    return result


if __name__ == "__main__":

    # Test general technical question.
    run_test(
        "general_question",
        "What exactly does time complexity measure?"
    )

    # Test unrelated conversation.
    run_test(
        "unrelated",
        "By the way, what is your favourite anime?"
    )

    print("\nInterview Response Agent tests passed!")
