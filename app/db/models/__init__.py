"""Import all ORM models here so Alembic can discover their metadata."""

from app.db.models.user import User
from app.db.models.question import QuestionBankItem
from app.db.models.interview import Interview, InterviewQuestion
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
from app.db.models.interaction import InterviewEvent, InterviewMessage
from app.db.models.submission import (
    Submission,
    SubmissionFailureCategory,
    SubmissionTestResult,
)

__all__ = [
    "User",
    "QuestionBankItem",
    "PreparationRun",
    "ResumeAnalysis",
    "ResumeSkill",
    "ResumeSkillEvidence",
    "ResumeProject",
    "ResumeProjectTechnology",
    "ResumeExperience",
    "ExperienceResponsibility",
    "ResumeEducation",
    "ResumeAnalysisItem",
    "RoleAnalysis",
    "RoleSkill",
    "RoleAnalysisItem",
    "InterviewPlan",
    "AssessmentTarget",
    "InterviewPlanItem",
    "Interview",
    "InterviewQuestion",
    "InterviewEvent",
    "InterviewMessage",
    "Submission",
    "SubmissionTestResult",
    "SubmissionFailureCategory",
]
