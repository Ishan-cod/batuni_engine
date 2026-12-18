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


class ResumeAnalysis(Base):
    """Structured resume analysis produced by the resume analyzer node."""

    __tablename__ = "resume_analyses"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    preparation_run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("preparation_runs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    candidate_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    professional_summary: Mapped[str] = mapped_column(Text, nullable=False)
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
        back_populates="resume_analysis"
    )
    skills: Mapped[list["ResumeSkill"]] = relationship(
        back_populates="resume_analysis",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ResumeSkill.position",
    )
    projects: Mapped[list["ResumeProject"]] = relationship(
        back_populates="resume_analysis",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ResumeProject.position",
    )
    experiences: Mapped[list["ResumeExperience"]] = relationship(
        back_populates="resume_analysis",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ResumeExperience.position",
    )
    education: Mapped[list["ResumeEducation"]] = relationship(
        back_populates="resume_analysis",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ResumeEducation.position",
    )
    items: Mapped[list["ResumeAnalysisItem"]] = relationship(
        back_populates="resume_analysis",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ResumeAnalysisItem.item_type, ResumeAnalysisItem.position",
    )


class ResumeSkill(Base):
    __tablename__ = "resume_skills"
    __table_args__ = (
        UniqueConstraint("resume_analysis_id", "position"),
        CheckConstraint("position >= 0", name="ck_resume_skills_position_nonnegative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    resume_analysis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("resume_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    resume_analysis: Mapped["ResumeAnalysis"] = relationship(back_populates="skills")
    evidence: Mapped[list["ResumeSkillEvidence"]] = relationship(
        back_populates="skill",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ResumeSkillEvidence.position",
    )


class ResumeSkillEvidence(Base):
    __tablename__ = "resume_skill_evidence"
    __table_args__ = (
        UniqueConstraint("skill_id", "position"),
        CheckConstraint(
            "position >= 0", name="ck_resume_skill_evidence_position_nonnegative"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    skill_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("resume_skills.id", ondelete="CASCADE"),
        nullable=False,
    )
    evidence: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    skill: Mapped["ResumeSkill"] = relationship(back_populates="evidence")


class ResumeProject(Base):
    __tablename__ = "resume_projects"
    __table_args__ = (
        UniqueConstraint("resume_analysis_id", "position"),
        CheckConstraint("position >= 0", name="ck_resume_projects_position_nonnegative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    resume_analysis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("resume_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    candidate_contribution: Mapped[str | None] = mapped_column(Text, nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    resume_analysis: Mapped["ResumeAnalysis"] = relationship(back_populates="projects")
    technologies: Mapped[list["ResumeProjectTechnology"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ResumeProjectTechnology.position",
    )


class ResumeProjectTechnology(Base):
    __tablename__ = "resume_project_technologies"
    __table_args__ = (
        UniqueConstraint("project_id", "position"),
        CheckConstraint(
            "position >= 0",
            name="ck_resume_project_technologies_position_nonnegative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("resume_projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    technology: Mapped[str] = mapped_column(String(150), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    project: Mapped["ResumeProject"] = relationship(back_populates="technologies")


class ResumeExperience(Base):
    __tablename__ = "resume_experiences"
    __table_args__ = (
        UniqueConstraint("resume_analysis_id", "position"),
        CheckConstraint(
            "position >= 0", name="ck_resume_experiences_position_nonnegative"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    resume_analysis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("resume_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(200), nullable=False)
    organization: Mapped[str | None] = mapped_column(String(200), nullable=True)
    duration: Mapped[str | None] = mapped_column(String(100), nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    resume_analysis: Mapped["ResumeAnalysis"] = relationship(
        back_populates="experiences"
    )
    responsibilities: Mapped[list["ExperienceResponsibility"]] = relationship(
        back_populates="experience",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ExperienceResponsibility.position",
    )


class ExperienceResponsibility(Base):
    __tablename__ = "experience_responsibilities"
    __table_args__ = (
        UniqueConstraint("experience_id", "position"),
        CheckConstraint(
            "position >= 0",
            name="ck_experience_responsibilities_position_nonnegative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    experience_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("resume_experiences.id", ondelete="CASCADE"),
        nullable=False,
    )
    responsibility: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    experience: Mapped["ResumeExperience"] = relationship(
        back_populates="responsibilities"
    )


class ResumeEducation(Base):
    __tablename__ = "resume_education"
    __table_args__ = (
        UniqueConstraint("resume_analysis_id", "position"),
        CheckConstraint(
            "position >= 0", name="ck_resume_education_position_nonnegative"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    resume_analysis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("resume_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    degree: Mapped[str] = mapped_column(String(200), nullable=False)
    institution: Mapped[str | None] = mapped_column(String(200), nullable=True)
    graduation_year: Mapped[str | None] = mapped_column(String(20), nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    resume_analysis: Mapped["ResumeAnalysis"] = relationship(back_populates="education")


class ResumeAnalysisItem(Base):
    """Ordered string items: achievements, claims to verify, or unclear details."""

    __tablename__ = "resume_analysis_items"
    __table_args__ = (
        UniqueConstraint("resume_analysis_id", "item_type", "position"),
        CheckConstraint(
            "item_type IN ('achievement', 'claim_to_verify', 'missing_or_unclear')",
            name="ck_resume_analysis_items_item_type",
        ),
        CheckConstraint(
            "position >= 0", name="ck_resume_analysis_items_position_nonnegative"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    resume_analysis_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("resume_analyses.id", ondelete="CASCADE"),
        nullable=False,
    )
    item_type: Mapped[str] = mapped_column(String(30), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    resume_analysis: Mapped["ResumeAnalysis"] = relationship(back_populates="items")
