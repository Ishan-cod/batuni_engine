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


class RoleAnalysis(Base):
    """Structured analysis of the target role and its job description."""

    __tablename__ = "role_analyses"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    preparation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("preparation_runs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    role_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    seniority: Mapped[str | None] = mapped_column(String(100), nullable=True)
    role_summary: Mapped[str] = mapped_column(Text, nullable=False)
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
        back_populates="role_analysis"
    )
    skills: Mapped[list["RoleSkill"]] = relationship(
        back_populates="role_analysis",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="RoleSkill.skill_type, RoleSkill.position",
    )
    items: Mapped[list["RoleAnalysisItem"]] = relationship(
        back_populates="role_analysis",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="RoleAnalysisItem.item_type, RoleAnalysisItem.position",
    )


class RoleSkill(Base):
    """A required or preferred skill extracted from the job description."""

    __tablename__ = "role_skills"
    __table_args__ = (
        UniqueConstraint("role_analysis_id", "skill_type", "position"),
        CheckConstraint(
            "skill_type IN ('required', 'preferred')",
            name="ck_role_skills_skill_type",
        ),
        CheckConstraint("position >= 0", name="ck_role_skills_position_nonnegative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    role_analysis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("role_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    skill_type: Mapped[str] = mapped_column(String(20), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    role_analysis: Mapped["RoleAnalysis"] = relationship(back_populates="skills")


class RoleAnalysisItem(Base):
    """Ordered role-analysis strings grouped by their source schema field."""

    __tablename__ = "role_analysis_items"
    __table_args__ = (
        UniqueConstraint("role_analysis_id", "item_type", "position"),
        CheckConstraint(
            "item_type IN ('responsibility', 'technical_domain', 'experience_requirement')",
            name="ck_role_analysis_items_item_type",
        ),
        CheckConstraint(
            "position >= 0", name="ck_role_analysis_items_position_nonnegative"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    role_analysis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("role_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    item_type: Mapped[str] = mapped_column(String(40), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    role_analysis: Mapped["RoleAnalysis"] = relationship(back_populates="items")
