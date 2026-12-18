
from app.question_bank.question_repository import JsonQuestionRepository

from app.question_factory.question_retriever import (
    build_question_retriever
)


repository = JsonQuestionRepository(
    "app/question_bank/questions.seed.json"
)

retriever = build_question_retriever(
    repository=repository,
    include_drafts=False,
    candidate_limit=10,
)

state = {
    "interview_plan": {
        "primary_coding_topic": "Arrays & Hash Maps",
        "secondary_coding_topics": ["Prefix Sum"],
        "coding_difficulty": "medium",
        "coding_time_minutes": 30,
    },
    "asked_question_ids": [
        "dsa.longest-subarray-sum-k.v1"
    ]
}

result = retriever(state)

candidates = result["retrieved_questions"]

candidate_ids = {
    question["question_id"]
    for question in candidates
}

assert (
    "dsa.longest-subarray-sum-k.v1"
    not in candidate_ids
)

assert result["retrieval_metadata"]["excluded_count"] == 1

print("\nRetrieved questions:")
for question in candidates:
    print(question["question_id"], question["title"])

print("\nQuestion Retriever exclusion test passed!")
