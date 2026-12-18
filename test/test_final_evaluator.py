from app.interaction.final_evaluator import (
    final_evaluator_node
)


state = {
    "event_type": "finish_interview",
    "end_reason": "finish_interview",

    "interview_plan": {
        "primary_dsa_topic": "Arrays & Hash Maps",
        "difficulty": "medium",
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

    "question_history": [
        {
            "question_id": "dsa.question-one.v1",
            "question_number": 1,
            "title": "Longest Subarray With Sum K",
            "difficulty": "medium",
            "topics": ["arrays", "prefix-sum"],
            "statement": "Find the longest subarray with sum K.",
            "constraints": ["1 <= N <= 100000"],
        },
        {
            "question_id": "dsa.question-two.v1",
            "question_number": 2,
            "title": "Two Sum",
            "difficulty": "easy",
            "topics": ["arrays", "hash-map"],
            "statement": "Find two elements whose sum equals the target.",
            "constraints": ["2 <= N <= 100000"],
        },
    ],

    "submission_history": [
        {
            "submission_id": "submission-001",
            "question_id": "dsa.question-one.v1",
            "language": "cpp17",
            "source_code": "int main() {}",
            "tests_total": 5,
            "tests_passed": 5,
            "tests_failed": 0,
            "all_passed": True,
            "outcome": "accepted",
        },
        {
            "submission_id": "submission-002",
            "question_id": "dsa.question-two.v1",
            "language": "cpp17",
            "source_code": "int main() {}",
            "tests_total": 5,
            "tests_passed": 3,
            "tests_failed": 2,
            "all_passed": False,
            "outcome": "wrong_answer",
        },
    ],

    "role_analysis": {
        "required_skills": [
            "C++",
            "Data Structures",
            "Algorithms"
        ],
        "technical_domains": [
            "Backend development"
        ]
    },

    "selected_question": {
        "title": "Longest Subarray With Sum K",
        "type": "dsa",
        "difficulty": "medium",
        "topics": ["arrays", "prefix-sum"],
        "statement": "Find the longest subarray with sum K.",
        "constraints": ["1 <= N <= 100000"]
    },

    "language": "cpp17",

    "current_code": """
    // Candidate's submitted solution
    """,

    "candidate_visible_result": {
        "outcome": "accepted",
        "tests_total": 5,
        "tests_passed": 5,
        "tests_failed": 0,
        "feedback": "All test cases passed."
    },

    "conversation_history": [
        {
            "role": "candidate",
            "type": "candidate_message",
            "content": (
                "I used prefix sums and a hash map "
                "to find the longest subarray."
            )
        },
        {
            "role": "assistant",
            "type": "discussion",
            "content": (
                "Can you explain why the approach works?"
            )
        },
        {
            "role": "candidate",
            "type": "candidate_message",
            "content": (
                "For each prefix sum, I check whether "
                "the required previous prefix exists."
            )
        }
    ]
}


# 1. Run evaluator
result = final_evaluator_node(state)

# 2. Debug question-submission mapping
print("\nQUESTION-SUBMISSION MAPPING:")

for question in state.get("question_history", []):
    question_id = question["question_id"]

    matching = [
        submission
        for submission in state.get("submission_history", [])
        if submission.get("question_id") == question_id
    ]

    print(question_id, "->", len(matching), "submissions")

print("\nALL SUBMISSION QUESTION IDs:")

for submission in state.get("submission_history", []):
    print(
        submission.get("submission_id"),
        "->",
        submission.get("question_id")
    )

# 3. Extract question assessments
question_assessments = (
    result["final_evaluation"]["question_assessments"]
)

# 4. Create lookup
assessments_by_id = {
    item["question_id"]: item
    for item in question_assessments
}

# 5. Verify both questions
assert assessments_by_id["dsa.question-one.v1"]["submission_count"] == 1

assert assessments_by_id["dsa.question-two.v1"]["submission_count"] == 1

# 6. Verify evaluation
evaluation = result["final_evaluation"]

assert result["interview_completed"] is True
assert result["final_evaluation_status"] == "completed"
assert evaluation["dimension_assessments"]

for item in evaluation["dimension_assessments"]:
    if item["evidence_level"] == "not_assessed":
        assert item["score"] is None

print("\nFinal Evaluator test passed!")