
from typing import Any

from app.question_bank.question_repository import (
    QuestionRepository
)

from app.question_factory.topic_mapping import (
    normalize_topic
)


DIFFICULTY_LEVEL = {
    "easy": 0,
    "medium": 1,
    "hard": 2,
}


def calculate_score(
    question: dict,
    plan: dict
) -> dict[str, Any]:

    # --------------------------------
    # 1. Topic relevance
    # --------------------------------

    primary_topic = plan.get(
        "primary_coding_topic", ""
    )

    secondary_topics = plan.get(
        "secondary_coding_topics", []
    )

    primary_tags = set(
        normalize_topic(primary_topic)
    )

    secondary_tags = set()

    for topic in secondary_topics:
        secondary_tags.update(
            normalize_topic(topic)
        )

    question_tags = {
        tag.lower()
        for tag in question.get("topics", [])
    }

    primary_matches = primary_tags & question_tags
    secondary_matches = secondary_tags & question_tags

    primary_score = (
        60 * len(primary_matches) / len(primary_tags)
        if primary_tags else 0
    )

    secondary_score = (
        15 * len(secondary_matches) / len(secondary_tags)
        if secondary_tags else 0
    )

    # --------------------------------
    # 2. Difficulty match
    # --------------------------------

    requested_difficulty = plan.get(
        "coding_difficulty", "medium"
    ).lower()

    actual_difficulty = question.get(
        "difficulty", "medium"
    ).lower()

    difficulty_difference = abs(
        DIFFICULTY_LEVEL.get(requested_difficulty, 1)
        - DIFFICULTY_LEVEL.get(actual_difficulty, 1)
    )

    if difficulty_difference == 0:
        difficulty_score = 25
    elif difficulty_difference == 1:
        difficulty_score = 12
    else:
        difficulty_score = 0

    # --------------------------------
    # 3. Time suitability
    # --------------------------------

    available_time = plan.get(
        "coding_time_minutes", 30
    )

    estimated_time = question.get(
        "duration_minutes", available_time
    )

    if estimated_time <= available_time:

        time_score = max(
            0,
            15 - abs(available_time - estimated_time) * 0.5
        )

        fits_time_budget = True

    else:

        time_score = max(
            -30,
            -(estimated_time - available_time) * 2
        )

        fits_time_budget = False

    # --------------------------------
    # Final score
    # --------------------------------

    total_score = (
        primary_score
        + secondary_score
        + difficulty_score
        + time_score
    )

    return {
        "total_score": round(total_score, 2),

        "score_breakdown": {
            "primary_topic": round(primary_score, 2),
            "secondary_topics": round(secondary_score, 2),
            "difficulty": difficulty_score,
            "time": round(time_score, 2),
        },

        "matched_topics": sorted(
            primary_matches | secondary_matches
        ),

        "fits_time_budget": fits_time_budget
    }


def build_question_selector(
    repository: QuestionRepository,
):

    def question_selector_node(state: dict) -> dict:

        plan = state.get("interview_plan")

        candidates = state.get("retrieved_questions", [])

        if not plan:
            raise ValueError("Interview plan is missing")

        if not candidates:
            raise ValueError(
                "No retrieved questions available for selection"
            )

        ranked = []

        for candidate in candidates:

            score_result = calculate_score(
                candidate,
                plan
            )

            ranked.append({
                "candidate": candidate,
                **score_result
            })

        # Highest score first.
        # Question ID provides deterministic tie-breaking.
        ranked.sort(
            key=lambda item: (
                -item["total_score"],
                item["candidate"]["question_id"]
            )
        )

        winner = ranked[0]

        candidate = winner["candidate"]

        # Retrieve the complete document from the repository.
        # Hidden tests and reference code remain backend-only.
        full_question = repository.get_by_question_id(
            question_id=candidate["question_id"],
            version=candidate["version"]
        )

        if full_question is None:
            raise ValueError(
                "Selected question was not found in repository"
            )

        print(
            f"\nSelected: {full_question['title']}",
            flush=True
        )

        print(
            f"Score: {winner['total_score']}",
            flush=True
        )

        return {
            "selected_question": full_question,

            "selection_metadata": {
                "question_id": candidate["question_id"],
                "score": winner["total_score"],
                "score_breakdown": winner["score_breakdown"],
                "matched_topics": winner["matched_topics"],
                "fits_time_budget": winner["fits_time_budget"],
                "candidates_considered": len(ranked)
            }
        }

    return question_selector_node
