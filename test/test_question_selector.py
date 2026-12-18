
import json

from app.question_bank.question_repository import (
    JsonQuestionRepository
)

from app.question_factory.question_retriever import (
    build_question_retriever
)

from app.question_factory.question_selector import (
    build_question_selector
)


repository = JsonQuestionRepository(
    "app/question_bank/questions.seed.json"
)


# Same plan used by our previous test
interview_plan = {
    "primary_coding_topic": "Arrays and Hash Maps",
    "secondary_coding_topics": [
        "Prefix Sum"
    ],
    "coding_difficulty": "medium",
    "coding_time_minutes": 30
}


# Node 1
retriever = build_question_retriever(
    repository=repository,
    include_drafts=True
)

retrieval_result = retriever({
    "interview_plan": interview_plan
})


# Node 2
selector = build_question_selector(repository)

state = {
    "interview_plan": interview_plan,
    **retrieval_result
}

result = selector(state)


print("\nSELECTION METADATA:")

print(json.dumps(
    result["selection_metadata"],
    indent=4
))


print("\nSELECTED QUESTION:")

print(
    result["selected_question"]["title"]
)


print("\nQUESTION STATEMENT:")

print(
    result["selected_question"]["statement"]
)


# Save the full selected document for Node 3
with open(
    "selected_question.json",
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        result["selected_question"],
        f,
        indent=4,
        ensure_ascii=False
    )


print("\nQuestion selection completed!")
