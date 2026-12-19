from __future__ import annotations

from typing import Any

from sqlalchemy import String, cast, select
from sqlalchemy.dialects.postgresql import ARRAY

from app.db.models.question import QuestionBankItem


class DatabaseQuestionRepository:
    """PostgreSQL-backed implementation of the Question Factory repository."""

    def __init__(self, session_factory):
        self._session_factory = session_factory

    @staticmethod
    def _payload(row: QuestionBankItem) -> dict[str, Any]:
        # Preserve the original question document shape expected by the graph.
        return dict(row.payload)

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
        excluded = exclude_question_ids or set()
        requested = {
            topic.lower().strip()
            for topic in topics
            if isinstance(topic, str) and topic.strip()
        }

        statement = select(QuestionBankItem).where(
            QuestionBankItem.status.in_(
                ["published", "draft"] if include_drafts else ["published"]
            ),
            QuestionBankItem.question_type == question_type,
        )

        if problem_type:
            statement = statement.where(
                QuestionBankItem.problem_type == problem_type
            )
        if excluded:
            statement = statement.where(
                QuestionBankItem.question_id.not_in(excluded)
            )
        if requested:
            statement = statement.where(
                QuestionBankItem.topics.has_any(
                    cast(sorted(requested), ARRAY(String))
                )
            )

        with self._session_factory() as session:
            rows = session.scalars(statement).all()

        matches: list[tuple[int, dict[str, Any]]] = []
        for row in rows:
            question = self._payload(row)
            question_topics = {
                value.lower().strip()
                for value in question.get("topics", [])
                if isinstance(value, str)
            }
            match_count = len(requested & question_topics)
            if requested and match_count == 0:
                continue
            matches.append((match_count, question))

        matches.sort(
            key=lambda item: (-item[0], item[1].get("question_id", ""), item[1].get("version", 0))
        )
        return [question for _, question in matches[:limit]]

    def get_by_question_id(
        self,
        question_id: str,
        version: int | None = None,
    ) -> dict[str, Any] | None:
        statement = select(QuestionBankItem).where(
            QuestionBankItem.question_id == question_id
        )
        if version is not None:
            statement = statement.where(QuestionBankItem.version == version)
        else:
            statement = statement.order_by(QuestionBankItem.version.desc())

        with self._session_factory() as session:
            row = session.scalars(statement).first()
            return self._payload(row) if row is not None else None
