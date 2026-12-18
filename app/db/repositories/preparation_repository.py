"""Persistence and cache access for the three-stage interview preparation.

The repository stores only structured analysis results and input fingerprints.
It never stores the original resume or job-description text.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Callable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.db.models.interview_plan import (
    AssessmentTarget,
    InterviewPlan,
    InterviewPlanItem,
)
from app.db.models.preparation import PreparationRun
from app.db.models.resume_analysis import (
    ExperienceResponsibility,
    ResumeAnalysis,
    ResumeAnalysisItem,
    ResumeEducation,
    ResumeExperience,
    ResumeProject,
    ResumeProjectTechnology,
    ResumeSkill,
    ResumeSkillEvidence,
)
from app.db.models.role_analysis import RoleAnalysis, RoleAnalysisItem, RoleSkill


SessionFactory = Callable[[], Session]


@dataclass(frozen=True, slots=True)
class PreparationVersionConfig:
    """Identifiers that invalidate cached results when model/prompts change.

    Set ``llm_model`` to the actual provider/model identifier used by app.llm.
    Bump each prompt version whenever its corresponding prompt changes.
    """

    llm_model: str
    resume_prompt_version: str = "v1"
    role_prompt_version: str = "v1"
    planner_prompt_version: str = "v1"

    def __post_init__(self) -> None:
        _validate_length("llm_model", self.llm_model, 150)
        _validate_length("resume_prompt_version", self.resume_prompt_version, 50)
        _validate_length("role_prompt_version", self.role_prompt_version, 50)
        _validate_length("planner_prompt_version", self.planner_prompt_version, 50)


@dataclass(frozen=True, slots=True)
class PreparationFingerprint:
    """Hashes and metadata required to persist or look up a preparation run."""

    input_fingerprint: str
    resume_fingerprint: str
    job_description_fingerprint: str | None
    target_role: str
    company_name: str | None
    llm_model: str
    resume_prompt_version: str
    role_prompt_version: str
    planner_prompt_version: str


def _validate_length(field: str, value: str, max_length: int) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    if len(value) > max_length:
        raise ValueError(f"{field} must be at most {max_length} characters")


def _normalized_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).replace("\r\n", "\n").replace("\r", "\n").strip()


def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def build_preparation_fingerprint(
    preparation_input: dict[str, Any],
    versions: PreparationVersionConfig,
) -> PreparationFingerprint:
    """Build stable cache keys from all inputs that affect preparation output."""

    resume_text = _normalized_text(preparation_input.get("resume_text"))
    target_role = _normalized_text(preparation_input.get("target_role"))
    company_name = _normalized_text(preparation_input.get("company_name")) or None
    job_description = _normalized_text(preparation_input.get("job_description"))

    if not resume_text:
        raise ValueError("Resume text is required to fingerprint preparation")
    if not target_role and not job_description:
        raise ValueError("Target role or job description is required")
    if target_role:
        _validate_length("target_role", target_role, 150)
    if company_name:
        _validate_length("company_name", company_name, 150)

    resume_fingerprint = _sha256(resume_text)
    job_description_fingerprint = _sha256(job_description) if job_description else None

    cache_material = {
        "cache_schema_version": 1,
        "resume_fingerprint": resume_fingerprint,
        "target_role": target_role,
        "company_name": company_name,
        "job_description_fingerprint": job_description_fingerprint,
        "llm_model": versions.llm_model,
        "resume_prompt_version": versions.resume_prompt_version,
        "role_prompt_version": versions.role_prompt_version,
        "planner_prompt_version": versions.planner_prompt_version,
    }
    canonical = json.dumps(
        cache_material,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )

    return PreparationFingerprint(
        input_fingerprint=_sha256(canonical),
        resume_fingerprint=resume_fingerprint,
        job_description_fingerprint=job_description_fingerprint,
        target_role=target_role or "Unspecified role",
        company_name=company_name,
        llm_model=versions.llm_model,
        resume_prompt_version=versions.resume_prompt_version,
        role_prompt_version=versions.role_prompt_version,
        planner_prompt_version=versions.planner_prompt_version,
    )


def _require_mapping(value: Any, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be a dictionary")
    return value


def _require_string(value: Any, field: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a string")
    return value


def _list_of_dicts(value: Any, field: str) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"{field} must be a list")
    result: list[dict[str, Any]] = []
    for index, item in enumerate(value):
        result.append(_require_mapping(item, f"{field}[{index}]"))
    return result


def _list_of_strings(value: Any, field: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"{field} must be a list")
    return [_require_string(item, f"{field}[{index}]") for index, item in enumerate(value)]


def _resume_analysis_model(data: dict[str, Any]) -> ResumeAnalysis:
    data = _require_mapping(data, "resume_analysis")

    skills = []
    for index, item in enumerate(_list_of_dicts(data.get("skills", []), "resume_analysis.skills")):
        skills.append(
            ResumeSkill(
                name=_require_string(item.get("name"), f"skills[{index}].name"),
                category=_require_string(item.get("category"), f"skills[{index}].category"),
                position=index,
                evidence=[
                    ResumeSkillEvidence(evidence=value, position=evidence_index)
                    for evidence_index, value in enumerate(
                        _list_of_strings(item.get("evidence", []), f"skills[{index}].evidence")
                    )
                ],
            )
        )

    projects = []
    for index, item in enumerate(_list_of_dicts(data.get("projects", []), "resume_analysis.projects")):
        projects.append(
            ResumeProject(
                name=_require_string(item.get("name"), f"projects[{index}].name"),
                description=_require_string(item.get("description"), f"projects[{index}].description"),
                candidate_contribution=item.get("candidate_contribution"),
                position=index,
                technologies=[
                    ResumeProjectTechnology(technology=value, position=technology_index)
                    for technology_index, value in enumerate(
                        _list_of_strings(item.get("technologies", []), f"projects[{index}].technologies")
                    )
                ],
            )
        )

    experiences = []
    # The Pydantic schema uses the singular field name ``experience``.
    for index, item in enumerate(_list_of_dicts(data.get("experience", []), "resume_analysis.experience")):
        experiences.append(
            ResumeExperience(
                role=_require_string(item.get("role"), f"experience[{index}].role"),
                organization=item.get("organization"),
                duration=item.get("duration"),
                position=index,
                responsibilities=[
                    ExperienceResponsibility(responsibility=value, position=responsibility_index)
                    for responsibility_index, value in enumerate(
                        _list_of_strings(item.get("responsibilities", []), f"experience[{index}].responsibilities")
                    )
                ],
            )
        )

    education = []
    for index, item in enumerate(_list_of_dicts(data.get("education", []), "resume_analysis.education")):
        education.append(
            ResumeEducation(
                degree=_require_string(item.get("degree"), f"education[{index}].degree"),
                institution=item.get("institution"),
                graduation_year=item.get("graduation_year"),
                position=index,
            )
        )

    text_items = []
    for item_type, source_field in (
        ("achievement", "achievements"),
        ("claim_to_verify", "claims_to_verify"),
        ("missing_or_unclear", "missing_or_unclear"),
    ):
        for index, value in enumerate(_list_of_strings(data.get(source_field, []), f"resume_analysis.{source_field}")):
            text_items.append(
                ResumeAnalysisItem(item_type=item_type, content=value, position=index)
            )

    return ResumeAnalysis(
        candidate_name=data.get("candidate_name"),
        professional_summary=_require_string(
            data.get("professional_summary"), "resume_analysis.professional_summary"
        ),
        skills=skills,
        projects=projects,
        experiences=experiences,
        education=education,
        items=text_items,
    )


def _role_analysis_model(data: dict[str, Any]) -> RoleAnalysis:
    data = _require_mapping(data, "role_analysis")
    skills = []

    for skill_type, source_field in (
        ("required", "required_skills"),
        ("preferred", "preferred_skills"),
    ):
        for index, item in enumerate(_list_of_dicts(data.get(source_field, []), f"role_analysis.{source_field}")):
            skills.append(
                RoleSkill(
                    skill_type=skill_type,
                    name=_require_string(item.get("name"), f"{source_field}[{index}].name"),
                    category=_require_string(item.get("category"), f"{source_field}[{index}].category"),
                    evidence=_require_string(item.get("evidence"), f"{source_field}[{index}].evidence"),
                    position=index,
                )
            )

    items = []
    for item_type, source_field in (
        ("responsibility", "responsibilities"),
        ("technical_domain", "technical_domains"),
        ("experience_requirement", "experience_requirements"),
    ):
        for index, value in enumerate(_list_of_strings(data.get(source_field, []), f"role_analysis.{source_field}")):
            items.append(RoleAnalysisItem(item_type=item_type, content=value, position=index))

    return RoleAnalysis(
        role_title=data.get("role_title"),
        seniority=data.get("seniority"),
        role_summary=_require_string(data.get("role_summary"), "role_analysis.role_summary"),
        skills=skills,
        items=items,
    )


def _interview_plan_model(data: dict[str, Any]) -> InterviewPlan:
    data = _require_mapping(data, "interview_plan")

    targets = []
    for index, item in enumerate(_list_of_dicts(data.get("assessment_targets", []), "interview_plan.assessment_targets")):
        targets.append(
            AssessmentTarget(
                skill=_require_string(item.get("skill"), f"assessment_targets[{index}].skill"),
                priority=_require_string(item.get("priority"), f"assessment_targets[{index}].priority"),
                assessment_method=_require_string(
                    item.get("assessment_method"), f"assessment_targets[{index}].assessment_method"
                ),
                reason=_require_string(item.get("reason"), f"assessment_targets[{index}].reason"),
                position=index,
            )
        )

    items = []
    for item_type, source_field in (
        ("secondary_coding_topic", "secondary_coding_topics"),
        ("resume_project_to_discuss", "resume_projects_to_discuss"),
        ("follow_up_area", "follow_up_areas"),
        ("evaluation_dimension", "evaluation_dimensions"),
    ):
        for index, value in enumerate(_list_of_strings(data.get(source_field, []), f"interview_plan.{source_field}")):
            items.append(InterviewPlanItem(item_type=item_type, content=value, position=index))

    return InterviewPlan(
        primary_coding_topic=_require_string(
            data.get("primary_coding_topic"), "interview_plan.primary_coding_topic"
        ),
        coding_difficulty=_require_string(
            data.get("coding_difficulty"), "interview_plan.coding_difficulty"
        ),
        coding_time_minutes=data.get("coding_time_minutes"),
        planning_rationale=_require_string(
            data.get("planning_rationale"), "interview_plan.planning_rationale"
        ),
        assessment_targets=targets,
        items=items,
    )


_LOAD_OPTIONS = (
    selectinload(PreparationRun.resume_analysis)
    .selectinload(ResumeAnalysis.skills)
    .selectinload(ResumeSkill.evidence),
    selectinload(PreparationRun.resume_analysis)
    .selectinload(ResumeAnalysis.projects)
    .selectinload(ResumeProject.technologies),
    selectinload(PreparationRun.resume_analysis)
    .selectinload(ResumeAnalysis.experiences)
    .selectinload(ResumeExperience.responsibilities),
    selectinload(PreparationRun.resume_analysis).selectinload(ResumeAnalysis.education),
    selectinload(PreparationRun.resume_analysis).selectinload(ResumeAnalysis.items),
    selectinload(PreparationRun.role_analysis).selectinload(RoleAnalysis.skills),
    selectinload(PreparationRun.role_analysis).selectinload(RoleAnalysis.items),
    selectinload(PreparationRun.interview_plan).selectinload(InterviewPlan.assessment_targets),
    selectinload(PreparationRun.interview_plan).selectinload(InterviewPlan.items),
)


class PreparationRepository:
    """Read/write completed preparation results using an injected session factory."""

    def __init__(self, session_factory: SessionFactory):
        if not callable(session_factory):
            raise TypeError("session_factory must be callable")
        self._session_factory = session_factory

    def get_completed(self, input_fingerprint: str) -> dict[str, Any] | None:
        """Return cached graph outputs, or None when no complete result exists."""
        with self._session_factory() as session:
            statement = (
                select(PreparationRun)
                .options(*_LOAD_OPTIONS)
                .where(
                    PreparationRun.input_fingerprint == input_fingerprint,
                    PreparationRun.status == "completed",
                )
            )
            run = session.scalar(statement)
            if run is None:
                return None
            return self._serialize_run(run)



    def get_completed_by_id(
        self,
        preparation_run_id: UUID | str,
    ) -> dict[str, Any] | None:
        """
        Restore a completed preparation result using its database ID.

        Returns the same dictionary structure as get_completed().
        """

        run_uuid = UUID(str(preparation_run_id))

        with self._session_factory() as session:
            statement = (
                select(PreparationRun)
                .options(*_LOAD_OPTIONS)
                .where(
                    PreparationRun.id == run_uuid,
                    PreparationRun.status == "completed",
                )
            )

            run = session.scalar(statement)

            if run is None:
                return None

            return self._serialize_run(run)




    def save_completed(
        self,
        fingerprint: PreparationFingerprint,
        outputs: dict[str, Any],
    ) -> UUID:
        """Persist all three structured outputs atomically and return run ID.

        If another request has already completed the same fingerprint, that
        completed record wins and is returned rather than being overwritten.
        """
        resume_data = _require_mapping(outputs.get("resume_analysis"), "resume_analysis")
        role_data = _require_mapping(outputs.get("role_analysis"), "role_analysis")
        plan_data = _require_mapping(outputs.get("interview_plan"), "interview_plan")

        _validate_length("target_role", fingerprint.target_role, 150)
        if fingerprint.company_name:
            _validate_length("company_name", fingerprint.company_name, 150)

        try:
            with self._session_factory() as session:
                with session.begin():
                    run = session.scalar(
                        select(PreparationRun)
                        .where(PreparationRun.input_fingerprint == fingerprint.input_fingerprint)
                        .with_for_update()
                    )

                    if run is not None and run.status == "completed":
                        return run.id

                    if run is None:
                        run = PreparationRun(
                            input_fingerprint=fingerprint.input_fingerprint,
                            resume_fingerprint=fingerprint.resume_fingerprint,
                            job_description_fingerprint=fingerprint.job_description_fingerprint,
                            target_role=fingerprint.target_role,
                            company_name=fingerprint.company_name,
                            llm_model=fingerprint.llm_model,
                            resume_prompt_version=fingerprint.resume_prompt_version,
                            role_prompt_version=fingerprint.role_prompt_version,
                            planner_prompt_version=fingerprint.planner_prompt_version,
                            status="completed",
                        )
                        session.add(run)
                    else:
                        run.resume_fingerprint = fingerprint.resume_fingerprint
                        run.job_description_fingerprint = fingerprint.job_description_fingerprint
                        run.target_role = fingerprint.target_role
                        run.company_name = fingerprint.company_name
                        run.llm_model = fingerprint.llm_model
                        run.resume_prompt_version = fingerprint.resume_prompt_version
                        run.role_prompt_version = fingerprint.role_prompt_version
                        run.planner_prompt_version = fingerprint.planner_prompt_version
                        run.status = "completed"

                    run.resume_analysis = _resume_analysis_model(resume_data)
                    run.role_analysis = _role_analysis_model(role_data)
                    run.interview_plan = _interview_plan_model(plan_data)
                    session.flush()
                    return run.id
        except IntegrityError:
            # A concurrent request may have inserted the same unique fingerprint.
            # If it completed successfully, reuse it; otherwise preserve the error.
            with self._session_factory() as session:
                existing_id = session.scalar(
                    select(PreparationRun.id).where(
                        PreparationRun.input_fingerprint == fingerprint.input_fingerprint,
                        PreparationRun.status == "completed",
                    )
                )
                if existing_id is not None:
                    return existing_id
            raise

    @staticmethod
    def _serialize_run(run: PreparationRun) -> dict[str, Any]:
        resume = run.resume_analysis
        role = run.role_analysis
        plan = run.interview_plan
        if resume is None or role is None or plan is None:
            raise RuntimeError(
                "Preparation run is marked completed but one or more analysis records are missing"
            )

        resume_items = {
            item_type: [
                item.content
                for item in resume.items
                if item.item_type == item_type
            ]
            for item_type in ("achievement", "claim_to_verify", "missing_or_unclear")
        }
        role_items = {
            item_type: [
                item.content
                for item in role.items
                if item.item_type == item_type
            ]
            for item_type in ("responsibility", "technical_domain", "experience_requirement")
        }
        plan_items = {
            item_type: [
                item.content
                for item in plan.items
                if item.item_type == item_type
            ]
            for item_type in (
                "secondary_coding_topic",
                "resume_project_to_discuss",
                "follow_up_area",
                "evaluation_dimension",
            )
        }

        return {
            "preparation_run_id": str(run.id),
            "resume_analysis": {
                "candidate_name": resume.candidate_name,
                "professional_summary": resume.professional_summary,
                "skills": [
                    {
                        "name": skill.name,
                        "category": skill.category,
                        "evidence": [entry.evidence for entry in skill.evidence],
                    }
                    for skill in resume.skills
                ],
                "projects": [
                    {
                        "name": project.name,
                        "description": project.description,
                        "technologies": [entry.technology for entry in project.technologies],
                        "candidate_contribution": project.candidate_contribution,
                    }
                    for project in resume.projects
                ],
                "experience": [
                    {
                        "role": experience.role,
                        "organization": experience.organization,
                        "duration": experience.duration,
                        "responsibilities": [
                            entry.responsibility for entry in experience.responsibilities
                        ],
                    }
                    for experience in resume.experiences
                ],
                "education": [
                    {
                        "degree": education.degree,
                        "institution": education.institution,
                        "graduation_year": education.graduation_year,
                    }
                    for education in resume.education
                ],
                "achievements": resume_items["achievement"],
                "claims_to_verify": resume_items["claim_to_verify"],
                "missing_or_unclear": resume_items["missing_or_unclear"],
            },
            "role_analysis": {
                "role_title": role.role_title,
                "seniority": role.seniority,
                "role_summary": role.role_summary,
                "required_skills": [
                    {"name": skill.name, "category": skill.category, "evidence": skill.evidence}
                    for skill in role.skills
                    if skill.skill_type == "required"
                ],
                "preferred_skills": [
                    {"name": skill.name, "category": skill.category, "evidence": skill.evidence}
                    for skill in role.skills
                    if skill.skill_type == "preferred"
                ],
                "responsibilities": role_items["responsibility"],
                "technical_domains": role_items["technical_domain"],
                "experience_requirements": role_items["experience_requirement"],
            },
            "interview_plan": {
                "primary_coding_topic": plan.primary_coding_topic,
                "secondary_coding_topics": plan_items["secondary_coding_topic"],
                "coding_difficulty": plan.coding_difficulty,
                "coding_time_minutes": plan.coding_time_minutes,
                "assessment_targets": [
                    {
                        "skill": target.skill,
                        "priority": target.priority,
                        "assessment_method": target.assessment_method,
                        "reason": target.reason,
                    }
                    for target in plan.assessment_targets
                ],
                "resume_projects_to_discuss": plan_items["resume_project_to_discuss"],
                "follow_up_areas": plan_items["follow_up_area"],
                "evaluation_dimensions": plan_items["evaluation_dimension"],
                "planning_rationale": plan.planning_rationale,
            },
        }
