from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.models.interview import Interview, InterviewQuestion


class InterviewRepository:
    """Read and update persisted interview session data."""

    _PROGRESS_FIELDS = {
        "status",
        "current_question_number",
        "interaction_started",
        "awaiting_end_confirmation",
        "end_reason",
        "interaction_status",
        "current_code",
        "current_language",
        "hint_level",
        "hints_used",
        "final_evaluation_status",
        "completed_at",
        "final_evaluation",
    }

    def __init__(self, session_factory):
        self._session_factory = session_factory

    @staticmethod
    def _to_uuid(interview_id: UUID | str) -> UUID:
        try:
            return UUID(str(interview_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("Invalid interview ID") from exc

    def get_interview_restore_data(
        self,
        interview_id: UUID | str,
    ) -> dict[str, Any] | None:
        """Load an interview and its assigned questions for recovery."""

        interview_uuid = self._to_uuid(interview_id)

        with self._session_factory() as session:
            statement = (
                select(Interview)
                .options(selectinload(Interview.questions))
                .where(Interview.id == interview_uuid)
            )

            interview = session.scalar(statement)

            if interview is None:
                return None

            return {
                "id": str(interview.id),
                "user_id": str(interview.user_id) if interview.user_id else None,
                "preparation_run_id": str(interview.preparation_run_id),
                "status": interview.status,
                "current_question_number": interview.current_question_number,
                "max_questions": interview.max_questions,
                "interaction_started": interview.interaction_started,
                "awaiting_end_confirmation": interview.awaiting_end_confirmation,
                "end_reason": interview.end_reason,
                "interaction_status": interview.interaction_status,
                "current_code": interview.current_code,
                "current_language": interview.current_language,
                "hint_level": interview.hint_level,
                "hints_used": interview.hints_used,
                "final_evaluation_status": interview.final_evaluation_status,
                "created_at": interview.created_at,
                "updated_at": interview.updated_at,
                "completed_at": interview.completed_at,
                "final_evaluation": interview.final_evaluation,
                "questions": [
                    {
                        "id": str(question.id),
                        "question_id": question.question_id,
                        "question_version": question.question_version,
                        "question_number": question.question_number,
                        "assigned_at": question.assigned_at,
                        "completed_at": question.completed_at,
                    }
                    for question in interview.questions
                ],
            }

    def list_for_user(self, user_id: UUID | str, limit: int = 100) -> list[dict[str, Any]]:
        """List a user's interviews, newest first, including saved results."""
        from app.db.models.preparation import PreparationRun

        user_uuid = UUID(str(user_id))
        with self._session_factory() as session:
            statement = (
                select(Interview)
                .options(selectinload(Interview.preparation_run))
                .where(Interview.user_id == user_uuid)
                .order_by(Interview.created_at.desc())
                .limit(max(1, min(limit, 200)))
            )
            interviews = session.scalars(statement).all()
            results: list[dict[str, Any]] = []
            for interview in interviews:
                evaluation = interview.final_evaluation or {}
                results.append({
                    "session_id": str(interview.id),
                    "status": interview.status,
                    "final_evaluation_status": interview.final_evaluation_status,
                    "target_role": (
                        interview.preparation_run.target_role
                        if interview.preparation_run else None
                    ),
                    "company_name": (
                        interview.preparation_run.company_name
                        if interview.preparation_run else None
                    ),
                    "created_at": interview.created_at,
                    "completed_at": interview.completed_at,
                    "overall_summary": evaluation.get("overall_summary"),
                    "overall_recommendation": evaluation.get("overall_recommendation"),
                    "final_evaluation": evaluation if evaluation else None,
                })
            return results

    def update_interview_progress(
        self,
        interview_id: UUID | str,
        **updates: Any,
    ) -> None:
        """Persist changes to the interview's current progress."""

        interview_uuid = self._to_uuid(interview_id)

        unknown_fields = set(updates) - self._PROGRESS_FIELDS
        if unknown_fields:
            raise ValueError(
                f"Unsupported interview fields: {sorted(unknown_fields)}"
            )

        if not updates:
            return

        with self._session_factory() as session:
            with session.begin():
                interview = session.get(Interview, interview_uuid)

                if interview is None:
                    raise ValueError(
                        f"Interview {interview_id} does not exist"
                    )

                for field, value in updates.items():
                    setattr(interview, field, value)

    def assign_question(
        self,
        interview_id: UUID | str,
        question_id: str,
        question_version: int,
        question_number: int,
        complete_previous: bool = True,
    ) -> str:
        """
        Assign a question to an interview.

        Repeating the same assignment is safe. Assigning a different
        question to an already-used question number raises an error.
        """

        interview_uuid = self._to_uuid(interview_id)

        if question_number < 1:
            raise ValueError("Question number must be at least 1")

        assignment_id: UUID

        with self._session_factory() as session:
            with session.begin():
                interview = session.scalar(
                    select(Interview)
                    .where(Interview.id == interview_uuid)
                    .with_for_update()
                )

                if interview is None:
                    raise ValueError(
                        f"Interview {interview_id} does not exist"
                    )

                existing = session.scalar(
                    select(InterviewQuestion).where(
                        InterviewQuestion.interview_id == interview_uuid,
                        InterviewQuestion.question_number == question_number,
                    )
                )

                if existing is not None:
                    if (
                        existing.question_id != question_id
                        or existing.question_version != question_version
                    ):
                        raise ValueError(
                            f"Question number {question_number} "
                            "is already assigned to another question"
                        )

                    assignment_id = existing.id

                else:
                    if complete_previous and question_number > 1:
                        previous = session.scalar(
                            select(InterviewQuestion).where(
                                InterviewQuestion.interview_id == interview_uuid,
                                InterviewQuestion.question_number
                                == question_number - 1,
                            )
                        )

                        if previous is not None and previous.completed_at is None:
                            previous.completed_at = datetime.now(timezone.utc)

                    assignment = InterviewQuestion(
                        interview_id=interview_uuid,
                        question_id=question_id,
                        question_version=question_version,
                        question_number=question_number,
                    )

                    session.add(assignment)
                    session.flush()

                    assignment_id = assignment.id

                interview.current_question_number = question_number

        return str(assignment_id)