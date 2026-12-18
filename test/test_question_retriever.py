
import json

from pathlib import Path

from app.question_bank.question_repository import (
    JsonQuestionRepository
)

from app.question_factory.question_retriever import (
    build_question_retriever
)


repository = JsonQuestionRepository(
    "app/question_bank/questions.seed.json"
)


# Development mode: allow draft seed questions.
retriever = build_question_retriever(
    repository=repository,
    include_drafts=True,
)


# Use a known test plan.
# We will use the actual Interview Planner output
# once its topic selection is consistently constrained.

interview_plan = {
    "primary_coding_topic": "Arrays and Hash Maps",
    "secondary_coding_topics": [
        "Prefix Sum"
    ],
    "coding_difficulty": "medium",
    "coding_time_minutes": 30
}


state = {
    "interview_plan": interview_plan
}


result = retriever(state)


print("\nRETRIEVAL METADATA:")

print(json.dumps(
    result["retrieval_metadata"],
    indent=4
))


print("\nMATCHING QUESTIONS:")

for question in result["retrieved_questions"]:

    print("\n-----------------------")

    print("ID:", question["question_id"])
    print("Title:", question["title"])
    print("Difficulty:", question["difficulty"])
    print("Topics:", question["topics"])
    print("Matched:", question["matched_topics"])
    print("Duration:", question["duration_minutes"])


Path("retrieved_questions.json").write_text(
    json.dumps(
        result["retrieved_questions"],
        indent=4
    ),
    encoding="utf-8"
)
