from app.interaction.submission_feedback_agent import (
    submission_feedback_agent_node
)

state = {
    "event_type": "code_submitted",

    "selected_question": {
        "title": "Longest Subarray With Sum K",
        "statement": "Find the longest subarray with sum K.",
        "constraints": ["1 <= N <= 100000"],
        "examples": []
    },

    "language": "cpp17",

    "current_code": """
    // Put a sample candidate solution here
    """,

    "candidate_visible_result": {
        "outcome": "accepted",
        "tests_total": 5,
        "tests_passed": 5,
        "tests_failed": 0,
        "feedback": "All test cases passed.",
        "public_diagnostics": []
    },

    "conversation_history": []
}

result = submission_feedback_agent_node(state)

print("\nINTERVIEWER RESPONSE:")
print(result["assistant_response"])

assert result["assistant_response"]

assert result["interaction_status"] == "response_ready"

assert len(result["conversation_history"]) == 2

print("\nSubmission Feedback Agent test passed!")