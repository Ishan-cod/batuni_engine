"""Run a local SQLite round-trip test for the preparation repository."""

import sys
from pathlib import Path

# Add the backend project root to Python's import path.
PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
import app.db.models  # noqa: F401 - register every model

from app.db.repositories.preparation_repository import (
    PreparationRepository,
    PreparationVersionConfig,
    build_preparation_fingerprint,
)


def main() -> None:
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )
    repository = PreparationRepository(SessionLocal)

    preparation_input = {
        "resume_text": "Candidate resume text for the repository round-trip test.",
        "target_role": "Backend Engineer",
        "company_name": "Example Corp",
        "job_description": "Build APIs and distributed backend services.",
    }
    versions = PreparationVersionConfig(
        llm_model="test-provider/test-model",
        resume_prompt_version="resume-v1",
        role_prompt_version="role-v1",
        planner_prompt_version="planner-v1",
    )
    fingerprint = build_preparation_fingerprint(preparation_input, versions)

    outputs = {
        "resume_analysis": {
            "candidate_name": "Test Candidate",
            "professional_summary": "A backend-focused engineer.",
            "skills": [
                {"name": "Python", "category": "Language", "evidence": ["Built APIs", "Used FastAPI"]}
            ],
            "projects": [
                {
                    "name": "API Platform",
                    "description": "A small API service.",
                    "technologies": ["Python", "FastAPI", "PostgreSQL"],
                    "candidate_contribution": "Designed and implemented the API.",
                }
            ],
            "experience": [
                {
                    "role": "Developer Intern",
                    "organization": "Example Labs",
                    "duration": "3 months",
                    "responsibilities": ["Implemented endpoints", "Wrote tests"],
                }
            ],
            "education": [
                {"degree": "B.Tech", "institution": "Example Institute", "graduation_year": "2028"}
            ],
            "achievements": ["Won a hackathon"],
            "claims_to_verify": ["Led a team of five"],
            "missing_or_unclear": ["Internship dates are unclear"],
        },
        "role_analysis": {
            "role_title": "Backend Engineer",
            "seniority": "Entry level",
            "role_summary": "Build and maintain backend services.",
            "required_skills": [
                {"name": "Python", "category": "Language", "evidence": "Python is required."}
            ],
            "preferred_skills": [
                {"name": "Docker", "category": "Tool", "evidence": "Docker is preferred."}
            ],
            "responsibilities": ["Build APIs"],
            "technical_domains": ["Backend systems"],
            "experience_requirements": ["Experience with relational databases"],
        },
        "interview_plan": {
            "primary_coding_topic": "Arrays and Hash Maps",
            "secondary_coding_topics": ["Binary Search"],
            "coding_difficulty": "medium",
            "coding_time_minutes": 30,
            "assessment_targets": [
                {
                    "skill": "Python",
                    "priority": "high",
                    "assessment_method": "coding",
                    "reason": "Core requirement.",
                }
            ],
            "resume_projects_to_discuss": ["API Platform"],
            "follow_up_areas": ["Database indexing"],
            "evaluation_dimensions": [
                "Correctness",
                "Complexity",
                "Edge cases",
                "Communication",
            ],
            "planning_rationale": "Assess fundamentals and practical backend experience.",
        },
    }

    run_id = repository.save_completed(fingerprint, outputs)
    repeated_run_id = repository.save_completed(fingerprint, outputs)
    assert repeated_run_id == run_id
    loaded = repository.get_completed(fingerprint.input_fingerprint)
    assert loaded is not None
    assert loaded["preparation_run_id"] == str(run_id)
    assert loaded["resume_analysis"] == outputs["resume_analysis"]
    assert loaded["role_analysis"] == outputs["role_analysis"]
    assert loaded["interview_plan"] == outputs["interview_plan"]

    # Fingerprints are deterministic and sensitive to all cache-relevant inputs.
    same_fingerprint = build_preparation_fingerprint(preparation_input, versions)
    assert same_fingerprint.input_fingerprint == fingerprint.input_fingerprint
    changed_model = build_preparation_fingerprint(
        preparation_input,
        PreparationVersionConfig(llm_model="test-provider/another-model"),
    )
    assert changed_model.input_fingerprint != fingerprint.input_fingerprint

    # The original resume is not present in any persisted result payload.
    assert "resume_text" not in loaded

    print("Preparation repository round-trip: PASS")
    print("Fingerprint determinism and invalidation: PASS")
    print("Persisted result includes all 3 analysis outputs: PASS")
    print("Repeated save reuses the completed preparation run: PASS")
    print("Raw resume text excluded from repository payload: PASS")
    print("Tables registered:", len(Base.metadata.tables))

    engine.dispose()


if __name__ == "__main__":
    main()
