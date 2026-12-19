from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class QuestionBankItem(Base):
    """Versioned question-bank record consumed by the Question Factory."""

    __tablename__ = "questions"
    __table_args__ = (
        Index(
            "ix_questions_selection",
            "status",
            "question_type",
            "problem_type",
            "difficulty",
        ),
        Index("ix_questions_topics_gin", "topics", postgresql_using="gin"),
    )

    question_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    question_type: Mapped[str] = mapped_column(String(40), nullable=False)
    problem_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    topics: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
