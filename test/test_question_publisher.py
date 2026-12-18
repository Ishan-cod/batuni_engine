
import json

from pathlib import Path

from app.question_factory.question_publisher import (
    build_question_publisher
)


# Load the full selected question from previous test.
selected_question = json.loads(
    Path("selected_question.json").read_text(
        encoding="utf-8"
    )
)


publisher = build_question_publisher(
    allow_drafts=True  # Development only
)


state = {
    "selected_question": selected_question
}


result = publisher(state)

public_question = result["public_question"]


print("\nPUBLIC QUESTION PAYLOAD:\n")

print(json.dumps(
    public_question,
    indent=4,
    ensure_ascii=False
))


# Verify that private information is not exposed.

forbidden_fields = [
    "hidden_test_cases",
    "reference_solution",
    "expected_approach",
    "expected_complexity",
    "evaluation",
    "editorial"
]

for field in forbidden_fields:
    assert field not in public_question, (
        f"Private field leaked: {field}"
    )


Path("public_question.json").write_text(
    json.dumps(
        public_question,
        indent=4,
        ensure_ascii=False
    ),
    encoding="utf-8"
)

print("\nQuestion Publisher completed successfully!")
