
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.db.database import SessionLocal
from app.db.models.interaction import (
    InterviewEvent,
    InterviewMessage,
)


class InteractionRepository:
    """Durable persistence for interview events and conversation messages."""

    ALLOWED_EVENT_TYPES = {
        "candidate_message",
        "code_submitted",
        "finish_interview",
        "time_expired",
    }

    ALLOWED_EVENT_STATUSES = {
        "processing",
        "completed",
        "failed",
        "interrupted",
    }

    ALLOWED_MESSAGE_ROLES = {
        "candidate",
        "assistant",
    }

    def __init__(self, session_factory=SessionLocal):
        self.session_factory = session_factory

    # ========================================================
    # EVENT PAYLOAD NORMALIZATION
    # ========================================================

    @staticmethod
    def _event_values(event: dict[str, Any]) -> dict[str, Any]:
        event_type = event.get("event_type")

        if not isinstance(event_type, str):
            raise ValueError("Event type is required")

        event_id = event.get("event_id")

        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("A valid event_id is required")

        candidate_message = event.get("candidate_message")
        source_code = event.get("current_code")
        language = event.get("language")
        submission_id = event.get("submission_id")

        if event_type == "candidate_message":
            if not isinstance(candidate_message, str):
                raise ValueError("Candidate message must be a string")

            source_code = None
            language = None
            submission_id = None

        elif event_type == "code_submitted":
            if not isinstance(source_code, str):
                raise ValueError("Submitted source code must be a string")

            if not isinstance(language, str) or not language.strip():
                raise ValueError("Submission language is required")

            candidate_message = None

        elif event_type in {"finish_interview", "time_expired"}:
            candidate_message = None
            source_code = None
            language = None
            submission_id = None

        else:
            raise ValueError(f"Unsupported event type: {event_type}")

        return {
            "client_event_id": event_id,
            "event_type": event_type,
            "candidate_message": candidate_message,
            "source_code": source_code,
            "language": language,
            "submission_id": submission_id,
        }

    @staticmethod
    def _same_payload(
        existing: InterviewEvent,
        incoming: dict[str, Any],
    ) -> bool:
        return (
            existing.event_type == incoming["event_type"]
            and existing.candidate_message
            == incoming["candidate_message"]
            and existing.source_code == incoming["source_code"]
            and existing.language == incoming["language"]
            and existing.submission_id == incoming["submission_id"]
        )

    # ========================================================
    # CLAIM EVENT
    # ========================================================

    def claim_event(
        self,
        interview_id: UUID | str,
        event: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Atomically claim an event using the database unique constraint.

        Returns:
            {
                "event_record_id": UUID,
                "is_new": bool,
                "status": str,
            }

        A repeated event ID with different content is rejected.
        """

        interview_uuid = UUID(str(interview_id))
        values = self._event_values(event)

        with self.session_factory() as db:
            new_record_id = uuid4()

            statement = (
                pg_insert(InterviewEvent)
                .values(
                    id=new_record_id,
                    interview_id=interview_uuid,
                    **values,
                    status="processing",
                )
                .on_conflict_do_nothing(
                    index_elements=[
                        InterviewEvent.interview_id,
                        InterviewEvent.client_event_id,
                    ]
                )
                .returning(InterviewEvent.id)
            )

            inserted_id = db.execute(statement).scalar_one_or_none()

            if inserted_id is not None:
                db.commit()

                return {
                    "event_record_id": inserted_id,
                    "is_new": True,
                    "status": "processing",
                }

            # The unique key already exists. Load and compare it.
            existing = db.scalar(
                select(InterviewEvent).where(
                    InterviewEvent.interview_id == interview_uuid,
                    InterviewEvent.client_event_id
                    == values["client_event_id"],
                )
            )

            if existing is None:
                raise RuntimeError(
                    "Event conflict occurred, but the existing event "
                    "could not be loaded"
                )

            if not self._same_payload(existing, values):
                raise ValueError(
                    "This event_id was already used with different content."
                )

            return {
                "event_record_id": existing.id,
                "is_new": False,
                "status": existing.status,
            }

    # ========================================================
    # UPDATE EVENT STATUS
    # ========================================================

    def update_event_status(
        self,
        event_record_id: UUID | str,
        status: str,
        interaction_status: str | None = None,
        error_message: str | None = None,
    ) -> None:
        if status not in self.ALLOWED_EVENT_STATUSES:
            raise ValueError(f"Invalid event status: {status}")

        event_uuid = UUID(str(event_record_id))

        with self.session_factory() as db:
            try:
                record = db.get(InterviewEvent, event_uuid)

                if record is None:
                    raise ValueError(
                        f"Interview event not found: {event_uuid}"
                    )

                record.status = status
                record.interaction_status = interaction_status
                record.error_message = error_message

                if status != "processing":
                    record.processed_at = datetime.now(timezone.utc)
                else:
                    record.processed_at = None

                db.commit()

            except Exception:
                db.rollback()
                raise

    # ========================================================
    # APPEND CONVERSATION HISTORY
    # ========================================================

    @staticmethod
    def _normalize_message(
        item: dict[str, Any],
    ) -> dict[str, Any]:
        role = item.get("role")

        if role not in InteractionRepository.ALLOWED_MESSAGE_ROLES:
            raise ValueError(f"Invalid conversation role: {role}")

        message_type = item.get("type") or "message"

        if not isinstance(message_type, str):
            raise ValueError("Message type must be a string")

        if len(message_type) > 60:
            raise ValueError(
                f"Message type exceeds 60 characters: {message_type}"
            )

        intent = item.get("intent")

        if intent is not None:
            if not isinstance(intent, str):
                raise ValueError("Message intent must be a string or None")

            if len(intent) > 60:
                raise ValueError(
                    f"Message intent exceeds 60 characters: {intent}"
                )

        content = item.get("content")

        if not isinstance(content, str):
            raise ValueError("Conversation message content must be a string")

        return {
            "role": role,
            "message_type": message_type,
            "intent": intent,
            "content": content,
        }

    def append_conversation_history(
        self,
        interview_id: UUID | str,
        conversation_history: list[dict[str, Any]],
        event_record_id: UUID | str | None = None,
    ) -> int:
        """
        Append only messages not already persisted.

        The graph's chronological conversation_history is treated as
        the canonical ordering. Existing database rows must match its
        prefix; this prevents duplicate or silently reordered messages.

        Returns the number of newly inserted messages.
        """

        interview_uuid = UUID(str(interview_id))

        if not isinstance(conversation_history, list):
            raise ValueError("conversation_history must be a list")

        normalized = [
            self._normalize_message(item)
            for item in conversation_history
        ]

        event_uuid = (
            UUID(str(event_record_id))
            if event_record_id is not None
            else None
        )

        with self.session_factory() as db:
            try:
                existing_rows = db.scalars(
                    select(InterviewMessage)
                    .where(
                        InterviewMessage.interview_id == interview_uuid
                    )
                    .order_by(InterviewMessage.sequence.asc())
                ).all()

                existing_history = [
                    {
                        "role": row.role,
                        "message_type": row.message_type,
                        "intent": row.intent,
                        "content": row.content,
                    }
                    for row in existing_rows
                ]

                existing_count = len(existing_history)

                if existing_count > len(normalized):
                    raise RuntimeError(
                        "Database conversation history is ahead of "
                        "the interaction graph state"
                    )

                if normalized[:existing_count] != existing_history:
                    raise RuntimeError(
                        "Database conversation history does not match "
                        "the interaction graph history prefix"
                    )

                new_messages = normalized[existing_count:]

                for offset, item in enumerate(new_messages, start=1):
                    db.add(
                        InterviewMessage(
                            interview_id=interview_uuid,
                            event_record_id=event_uuid,
                            sequence=existing_count + offset,
                            role=item["role"],
                            message_type=item["message_type"],
                            intent=item["intent"],
                            content=item["content"],
                        )
                    )

                db.commit()

                return len(new_messages)

            except Exception:
                db.rollback()
                raise

    # ========================================================
    # LOAD CONVERSATION HISTORY
    # ========================================================

    def get_conversation_history(
        self,
        interview_id: UUID | str,
    ) -> list[dict[str, Any]]:
        """Reconstruct the graph's conversation_history structure."""

        interview_uuid = UUID(str(interview_id))

        with self.session_factory() as db:
            records = db.scalars(
                select(InterviewMessage)
                .where(
                    InterviewMessage.interview_id == interview_uuid
                )
                .order_by(InterviewMessage.sequence.asc())
            ).all()

            history = []

            for record in records:
                item = {
                    "role": record.role,
                    "type": record.message_type,
                    "content": record.content,
                }

                if record.intent is not None:
                    item["intent"] = record.intent

                history.append(item)

            return history

    # ========================================================
    # LOAD EVENT HISTORY
    # ========================================================

    def get_event_history(
        self,
        interview_id: UUID | str,
    ) -> list[dict[str, Any]]:
        """Return event metadata without storing serialized payloads."""

        interview_uuid = UUID(str(interview_id))

        with self.session_factory() as db:
            records = db.scalars(
                select(InterviewEvent)
                .where(
                    InterviewEvent.interview_id == interview_uuid
                )
                .order_by(
                    InterviewEvent.created_at.asc(),
                    InterviewEvent.id.asc(),
                )
            ).all()

            return [
                {
                    "event_record_id": str(record.id),
                    "event_id": record.client_event_id,
                    "event_type": record.event_type,
                    "status": record.status,
                    "interaction_status": record.interaction_status,
                    "created_at": (
                        record.created_at.isoformat()
                        if record.created_at
                        else None
                    ),
                    "processed_at": (
                        record.processed_at.isoformat()
                        if record.processed_at
                        else None
                    ),
                }
                for record in records
            ]
