
import json

from langgraph.checkpoint.memory import InMemorySaver

from app.question_bank.question_repository import (
    JsonQuestionRepository
)

from app.question_factory.graph import (
    build_question_factory_graph
)


# 1. Initialize repository
repository = JsonQuestionRepository(
    "app/question_bank/questions.seed.json"
)


# 2. Build graph
question_factory = build_question_factory_graph(
    repository=repository,
    include_drafts=True,  # Development only
    checkpointer=InMemorySaver()
)


# 3. Input from Interview Preparation
interview_plan = {
    "primary_coding_topic": "Arrays and Hash Maps",

    "secondary_coding_topics": [
        "Prefix Sum"
    ],

    "coding_difficulty": "medium",

    "coding_time_minutes": 30
}


initial_state = {
    "interview_plan": interview_plan
}


config = {
    "configurable": {
        "thread_id": "question-factory-test-001"
    }
}


# 4. Invoke entire graph
print("\nStarting Question Factory...\n")

result = question_factory.invoke(
    initial_state,
    config=config
)


# 5. Display selection
print("\nSELECTION METADATA:")

print(json.dumps(
    result["selection_metadata"],
    indent=4
))


# 6. Display public question
print("\nPUBLIC QUESTION:")

print(json.dumps(
    result["public_question"],
    indent=4
))


# 7. Security check
private_fields = [
    "hidden_test_cases",
    "reference_solution",
    "expected_approach",
    "expected_complexity"
]

for field in private_fields:
    assert field not in result["public_question"], (
        f"Private field exposed: {field}"
    )


print("\nQuestion Factory completed successfully!")
