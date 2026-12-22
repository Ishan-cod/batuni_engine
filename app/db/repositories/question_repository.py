
from __future__ import annotations

import os
from typing import Any

from sqlalchemy import String, and_, cast, func, select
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

        # Temporary testing is explicitly restricted to local/test environments.
        raw_allowlist = os.getenv("QUESTION_TEST_ALLOWLIST", "").strip()
        app_environment = os.getenv("AI_VUE_ENV", "").strip().lower()

        if raw_allowlist and app_environment not in {
            "local",
            "development",
            "test",
        }:
            raise RuntimeError(
                "QUESTION_TEST_ALLOWLIST can only be used in "
                "local, development, or test environments."
            )

        test_allowlist = {
            question_id.strip()
            for question_id in raw_allowlist.split(",")
            if question_id.strip()
        }

        eligible_statuses = (
            ["published", "draft"]
            if include_drafts
            else ["published"]
        )

        # Find the newest eligible version of each question.
        latest_versions_query = (
            select(
                QuestionBankItem.question_id.label("question_id"),
                func.max(QuestionBankItem.version).label("version"),
            )
            .where(
                QuestionBankItem.status.in_(eligible_statuses),
                QuestionBankItem.question_type == question_type,
            )
        )

        # Restrict the database candidate pool when testing.
        if test_allowlist:
            latest_versions_query = latest_versions_query.where(
                QuestionBankItem.question_id.in_(test_allowlist)
            )

        latest_versions = (
            latest_versions_query
            .group_by(QuestionBankItem.question_id)
            .subquery()
        )

        statement = (
            select(QuestionBankItem)
            .join(
                latest_versions,
                and_(
                    QuestionBankItem.question_id == latest_versions.c.question_id,
                    QuestionBankItem.version == latest_versions.c.version,
                ),
            )
            .where(
                QuestionBankItem.status.in_(eligible_statuses)
            )
        )

        if problem_type:
            statement = statement.where(
                QuestionBankItem.problem_type == problem_type
            )

        if excluded:
            statement = statement.where(
                QuestionBankItem.question_id.not_in(excluded)
            )

        # Normal selection uses topic matching.
        # Testing allowlists deliberately bypass topic matching.
        if requested and not test_allowlist:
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

            if requested and match_count == 0 and not test_allowlist:
                continue

            matches.append((match_count, question))

        matches.sort(
            key=lambda item: (
                -item[0],
                item[1].get("question_id", ""),
                item[1].get("version", 0),
            )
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
            statement = statement.where(
                QuestionBankItem.version == version
            )
        else:
            statement = statement.order_by(
                QuestionBankItem.version.desc()
            )

        with self._session_factory() as session:
            row = session.scalars(statement).first()
            return self._payload(row) if row is not None else None

    def create_next_version(
        self,
        question: dict[str, Any],
        *,
        status: str,
    ) -> dict[str, Any]:

        question_id = question["question_id"]

        with self._session_factory() as session:
            with session.begin():

                latest_version = session.scalar(
                    select(func.max(QuestionBankItem.version)).where(
                        QuestionBankItem.question_id == question_id
                    )
                ) or 0

                version = int(latest_version) + 1

                payload = dict(question)

                payload.update({
                    "question_id": question_id,
                    "version": version,
                    "status": status,
                    "type": "dsa",
                    "question_type": "coding",
                    "problem_type": "dsa",
                })

                row = QuestionBankItem(
                    question_id=question_id,
                    version=version,
                    status=status,
                    question_type="coding",
                    problem_type="dsa",
                    difficulty=payload["difficulty"],
                    title=payload["title"],
                    topics=payload["topics"],
                    duration_minutes=payload["duration_minutes"],
                    payload=payload,
                )

                session.add(row)
                session.flush()

        return payload
