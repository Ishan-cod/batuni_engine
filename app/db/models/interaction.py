from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class InterviewEvent(Base):
    """One incoming event and its processing/idempotency record."""

    __tablename__ = "interview_events"
    __table_args__ = (
        UniqueConstraint(
            "interview_id",
            "client_event_id",
            name="uq_interview_events_client_event",
        ),
        CheckConstraint(
            """
            event_type IN (
                'candidate_message',
                'code_submitted',
                'finish_interview',
                'time_expired'
            )
            """,
            name="interview_event_type_check",
        ),
        CheckConstraint(
            """
            status IN (
                'processing',
                'completed',
                'failed',
                'interrupted'
            )
            """,
            name="interview_event_status_check",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    interview_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("interviews.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # ID supplied by the frontend.
    client_event_id: Mapped[str] = mapped_column(
        String(120),
        nullable=False,
    )

    event_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    # Event-specific input fields.
    # Only the relevant fields are populated.
    candidate_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    source_code: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    language: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    submission_id: Mapped[str | None] = mapped_column(
        String(120),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'processing'"),
    )

    interaction_status: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )


class InterviewMessage(Base):
    """Chronologically ordered candidate/interviewer messages."""

    __tablename__ = "interview_messages"
    __table_args__ = (
        UniqueConstraint(
            "interview_id",
            "sequence",
            name="uq_interview_messages_sequence",
        ),
        CheckConstraint(
            "role IN ('candidate', 'assistant')",
            name="interview_message_role_check",
        ),
        CheckConstraint(
            "sequence >= 1",
            name="interview_message_sequence_check",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    interview_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("interviews.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    event_record_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("interview_events.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    sequence: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    message_type: Mapped[str] = mapped_column(
        String(60),
        nullable=False,
    )

    intent: Mapped[str | None] = mapped_column(
        String(60),
        nullable=True,
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )