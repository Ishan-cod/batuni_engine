from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
    Text
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import JSONB

from app.db.base import Base


class Interview(Base):
    """A real interview session created from a preparation run."""

    __tablename__ = "interviews"
    __table_args__ = (
        CheckConstraint(
            "status IN ('ready', 'active', 'completed', 'failed')",
            name="interview_status_check",
        ),
        CheckConstraint(
            "current_question_number >= 1",
            name="interview_question_number_check",
        ),
        CheckConstraint(
            "max_questions >= 1",
            name="interview_max_questions_check",
        ),
        CheckConstraint(
            "hint_level >= 0",
            name="interview_hint_level_nonnegative",
        ),
        CheckConstraint(
            "hints_used >= 0",
            name="interview_hints_used_nonnegative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    preparation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("preparation_runs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    # Nullable only to preserve interviews created before account ownership.
    # All newly created interviews receive the authenticated user's ID.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, server_default=text("'ready'")
    )
    current_question_number: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("1")
    )
    max_questions: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("3")
    )
    interaction_started: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    awaiting_end_confirmation: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    end_reason: Mapped[str | None] = mapped_column(String(40), nullable=True)

    interaction_status: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    current_code: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    current_language: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    hint_level: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )

    hints_used: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default=text("0"),
    )

    final_evaluation_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        server_default=text("'not_started'"),
    )


    final_evaluation: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )


    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    preparation_run: Mapped["PreparationRun"] = relationship(
        back_populates="interviews"
    )
    questions: Mapped[list["InterviewQuestion"]] = relationship(
        back_populates="interview",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="InterviewQuestion.question_number",
    )


class InterviewQuestion(Base):
    """A versioned question assigned to an interview session."""

    __tablename__ = "interview_questions"
    __table_args__ = (
        CheckConstraint(
            "question_number >= 1", name="interview_question_positive_number"
        ),
        UniqueConstraint(
            "interview_id",
            "question_id",
            "question_version",
            name="uq_interview_question_version",
        ),
        UniqueConstraint(
            "interview_id",
            "question_number",
            name="uq_interview_question_number",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    interview_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("interviews.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question_id: Mapped[str] = mapped_column(String(100), nullable=False)
    question_version: Mapped[int] = mapped_column(Integer, nullable=False)
    question_number: Mapped[int] = mapped_column(Integer, nullable=False)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    interview: Mapped["Interview"] = relationship(back_populates="questions")
