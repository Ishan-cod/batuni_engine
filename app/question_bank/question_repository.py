
import json

from pathlib import Path
from typing import Any, Protocol


class QuestionRepository(Protocol):

    def find_candidates(
        self,
        *,
        topics: list[str],
        question_type: str = "coding",
        problem_type: str | None = "dsa",
        limit: int = 10,
        include_drafts: bool = False,
        exclude_question_ids: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        ...

    def get_by_question_id(
        self,
        question_id: str,
        version: int | None = None,
    ) -> dict[str, Any] | None:
        ...


class JsonQuestionRepository:

    def __init__(self, seed_path: str | Path):

        payload = json.loads(
            Path(seed_path).read_text(encoding="utf-8")
        )

        # Support either a list of questions or
        # an object containing a questions array.
        self.questions = (
            payload["questions"]
            if isinstance(payload, dict)
            else payload
        )

    def find_candidates(
        self,
        *,
        topics: list[str],
        question_type: str = "coding",
        problem_type: str | None = "dsa",
        limit: int = 10,
        include_drafts: bool = False,
        exclude_question_ids: set[str] | None = None,
    ) -> list[dict[str, Any]]:

        excluded_ids = exclude_question_ids or set()
        requested = {
            topic.lower().strip()
            for topic in topics
            if isinstance(topic, str) and topic.strip()
        }

        matches = []

        for question in self.questions:

            if question.get("question_id") in excluded_ids:
                continue

            # Only published questions in production.
            if question.get("status") != "published":

                if not (
                    include_drafts
                    and question.get("status") == "draft"
                ):
                    continue

            # Older seed documents use `type: "dsa"` for the problem
            # category, while newer documents may separate this into
            # `question_type: "coding"` and `problem_type: "dsa"`.
            # Treat both representations consistently so adding questions
            # in either format does not silently exclude them.
            legacy_type = question.get("type")
            actual_question_type = question.get("question_type")
            if actual_question_type is None:
                if legacy_type in {"coding", "dsa"}:
                    actual_question_type = "coding"

            if actual_question_type != question_type:
                continue

            actual_problem_type = question.get("problem_type")
            if actual_problem_type is None and legacy_type == "dsa":
                actual_problem_type = "dsa"

            if (
                problem_type
                and actual_problem_type != problem_type
            ):
                continue

            question_topics = {
                topic.lower().strip()
                for topic in question.get("topics", [])
                if isinstance(topic, str)
            }

            matched_topics = requested & question_topics

            if not matched_topics:
                continue

            matches.append(
                (len(matched_topics), question)
            )

        # More relevant topic matches come first.
        matches.sort(
            key=lambda item: (
                -item[0],
                item[1].get("question_id", "")
            )
        )

        return [
            question
            for _, question in matches[:limit]
        ]

    def get_by_question_id(
        self,
        question_id: str,
        version: int | None = None,
    ) -> dict[str, Any] | None:

        for question in self.questions:

            if question["question_id"] != question_id:
                continue

            if (
                version is not None
                and question["version"] != version
            ):
                continue

            return question

        return None
