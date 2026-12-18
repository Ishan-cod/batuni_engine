
from app.question_bank.question_repository import QuestionRepository

from app.question_factory.topic_mapping import extract_topics


def build_question_retriever(
    repository: QuestionRepository,
    include_drafts: bool = False,
    candidate_limit: int = 10,
):

    def question_retriever_node(state: dict) -> dict:

        plan = state.get("interview_plan")

        if not plan:
            raise ValueError("Interview plan is missing")

        topics = extract_topics(plan)

        if not topics:
            raise ValueError(
                "No searchable topics in interview plan"
            )

        # Questions already used in this interview.
        asked_question_ids = set(
            state.get("asked_question_ids", [])
        )

        print(
            f"\nSearching question bank: {topics}",
            flush=True
        )

        print(
            f"Excluding {len(asked_question_ids)} previously asked questions.",
            flush=True
        )

        questions = repository.find_candidates(
            topics=topics,
            question_type="coding",
            problem_type="dsa",
            limit=candidate_limit,
            include_drafts=include_drafts,
            exclude_question_ids=asked_question_ids,
        )

        # Return only metadata needed by the selector.
        candidates = []

        for question in questions:

            matched = sorted(
                set(topics) & set(question.get("topics", []))
            )

            candidates.append({
                "question_id": question["question_id"],
                "version": question["version"],
                "title": question["title"],
                "difficulty": question["difficulty"],
                "topics": question["topics"],
                "duration_minutes": question["duration_minutes"],
                "matched_topics": matched,
            })

        print(
            f"Found {len(candidates)} unused matching questions.",
            flush=True
        )

        return {
            "retrieved_questions": candidates,

            "retrieval_metadata": {
                "requested_topics": topics,
                "total_found": len(candidates),
                "excluded_count": len(asked_question_ids),
                "status": (
                    "success" if candidates else "no_matches"
                )
            }
        }

    return question_retriever_node
