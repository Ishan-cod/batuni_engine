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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


CODING_TOPICS = (
    "Arrays and Hash Maps",
    "Two Pointers",
    "Sliding Window",
    "Prefix Sum",
    "Binary Search",
    "Sorting",
    "Stacks and Queues",
    "Linked Lists",
    "Trees",
    "Graphs",
    "Greedy Algorithms",
    "Dynamic Programming",
)


class InterviewPlan(Base):
    """The generated interview plan associated with a preparation run."""

    __tablename__ = "interview_plans"
    __table_args__ = (
        CheckConstraint(
            "primary_coding_topic IN ("
            "'Arrays and Hash Maps', 'Two Pointers', 'Sliding Window', "
            "'Prefix Sum', 'Binary Search', 'Sorting', 'Stacks and Queues', "
            "'Linked Lists', 'Trees', 'Graphs', 'Greedy Algorithms', "
            "'Dynamic Programming')",
            name="ck_interview_plans_primary_coding_topic",
        ),
        CheckConstraint(
            "coding_difficulty IN ('easy', 'medium', 'hard')",
            name="ck_interview_plans_coding_difficulty",
        ),
        CheckConstraint(
            "coding_time_minutes IN (25, 30, 35)",
            name="ck_interview_plans_coding_time_minutes",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    preparation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("preparation_runs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    primary_coding_topic: Mapped[str] = mapped_column(String(80), nullable=False)
    coding_difficulty: Mapped[str] = mapped_column(String(10), nullable=False)
    coding_time_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    planning_rationale: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    preparation_run: Mapped["PreparationRun"] = relationship(
        back_populates="interview_plan"
    )
    assessment_targets: Mapped[list["AssessmentTarget"]] = relationship(
        back_populates="interview_plan",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="AssessmentTarget.position",
    )
    items: Mapped[list["InterviewPlanItem"]] = relationship(
        back_populates="interview_plan",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="InterviewPlanItem.item_type, InterviewPlanItem.position",
    )


class AssessmentTarget(Base):
    __tablename__ = "assessment_targets"
    __table_args__ = (
        UniqueConstraint("interview_plan_id", "position"),
        CheckConstraint(
            "priority IN ('high', 'medium', 'low')",
            name="ck_assessment_targets_priority",
        ),
        CheckConstraint(
            "assessment_method IN ('coding', 'technical_discussion', 'project_discussion')",
            name="ck_assessment_targets_assessment_method",
        ),
        CheckConstraint(
            "position >= 0", name="ck_assessment_targets_position_nonnegative"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    interview_plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("interview_plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    skill: Mapped[str] = mapped_column(String(150), nullable=False)
    priority: Mapped[str] = mapped_column(String(10), nullable=False)
    assessment_method: Mapped[str] = mapped_column(String(30), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    interview_plan: Mapped["InterviewPlan"] = relationship(
        back_populates="assessment_targets"
    )


class InterviewPlanItem(Base):
    """Ordered list values from the remaining InterviewPlan schema fields."""

    __tablename__ = "interview_plan_items"
    __table_args__ = (
        UniqueConstraint("interview_plan_id", "item_type", "position"),
        CheckConstraint(
            "item_type IN ('secondary_coding_topic', 'resume_project_to_discuss', "
            "'follow_up_area', 'evaluation_dimension')",
            name="ck_interview_plan_items_item_type",
        ),
        CheckConstraint(
            "position >= 0", name="ck_interview_plan_items_position_nonnegative"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    interview_plan_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("interview_plans.id", ondelete="CASCADE"),
        nullable=False,
    )
    item_type: Mapped[str] = mapped_column(String(40), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    interview_plan: Mapped["InterviewPlan"] = relationship(back_populates="items")
