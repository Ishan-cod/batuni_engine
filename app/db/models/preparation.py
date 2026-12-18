from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, String, Uuid, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class PreparationRun(Base):
    """A cached preparation result for a resume + target-role input."""

    __tablename__ = "preparation_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'completed', 'failed')",
            name="ck_preparation_runs_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    # Hash of all cache-relevant inputs, including model and prompt versions.
    input_fingerprint: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True
    )
    resume_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    job_description_fingerprint: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )

    target_role: Mapped[str] = mapped_column(String(150), nullable=False)
    company_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    llm_model: Mapped[str] = mapped_column(String(150), nullable=False)

    resume_prompt_version: Mapped[str] = mapped_column(String(50), nullable=False)
    role_prompt_version: Mapped[str] = mapped_column(String(50), nullable=False)
    planner_prompt_version: Mapped[str] = mapped_column(String(50), nullable=False)

    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    resume_analysis: Mapped[ResumeAnalysis | None] = relationship(
        back_populates="preparation_run",
        cascade="all, delete-orphan",
        uselist=False,
        passive_deletes=True,
    )
    role_analysis: Mapped[RoleAnalysis | None] = relationship(
        back_populates="preparation_run",
        cascade="all, delete-orphan",
        uselist=False,
        passive_deletes=True,
    )
    interview_plan: Mapped[InterviewPlan | None] = relationship(
        back_populates="preparation_run",
        cascade="all, delete-orphan",
        uselist=False,
        passive_deletes=True,
    )
    # Sessions reference a preparation run with ON DELETE RESTRICT, so a
    # preparation result cannot be removed while interview sessions use it.
    interviews: Mapped[list["Interview"]] = relationship(
        back_populates="preparation_run",
        passive_deletes=True,
    )
