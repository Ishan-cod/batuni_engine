
def build_question_publisher(
    allow_drafts: bool = False
):

    def question_publisher_node(state: dict) -> dict:

        question = state.get("selected_question")

        if not question:
            raise ValueError(
                "Selected question is missing"
            )

        # Production should publish only verified questions.
        # Drafts are allowed only during local development.
        status = question.get("status")

        if status != "published" and not allow_drafts:
            raise ValueError(
                "Question is not published"
            )

        # Validate essential fields.
        required_fields = [
            "question_id",
            "title",
            "difficulty",
            "statement",
            "input_format",
            "output_format",
            "examples",
            "supported_languages",
            "execution_limits"
        ]

        for field in required_fields:
            if not question.get(field):
                raise ValueError(
                    f"Question is missing required field: {field}"
                )

        # Construct an explicit frontend-safe payload.
        # Never return the original database document.

        public_question = {
            "question_id": question["question_id"],

            "version": question["version"],

            "title": question["title"],

            "type": question.get("type", "dsa"),

            "difficulty": question["difficulty"],

            "topics": question.get("topics", []),

            "duration_minutes": question["duration_minutes"],

            "statement": question["statement"],

            "input_format": question["input_format"],

            "output_format": question["output_format"],

            "constraints": question["constraints"],

            "examples": [
                {
                    "input": example["input"],
                    "output": example["output"],
                    "explanation": example.get(
                        "explanation", ""
                    )
                }
                for example in question["examples"]
            ],

            "supported_languages": question[
                "supported_languages"
            ],

            "execution_limits": question[
                "execution_limits"
            ]
        }

        print(
            f"\nPublished question: {question['title']}",
            flush=True
        )

        return {
            "public_question": public_question
        }

    return question_publisher_node
