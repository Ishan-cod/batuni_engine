from pydantic import BaseModel, Field
from typing import Optional, Literal

# PHASE - 01
class Skill(BaseModel):
    name: str
    category: str
    evidence: list[str] = Field(default_factory=list)


class Project(BaseModel):
    name: str
    description: str
    technologies: list[str] = Field(default_factory=list)
    candidate_contribution: Optional[str] = None


class Experience(BaseModel):
    role: str
    organization: Optional[str] = None
    duration: Optional[str] = None
    responsibilities: list[str] = Field(default_factory=list)


class Education(BaseModel):
    degree: str
    institution: Optional[str] = None
    graduation_year: Optional[str] = None


class ResumeAnalysis(BaseModel):
    candidate_name: Optional[str] = None

    professional_summary: str

    skills: list[Skill] = Field(default_factory=list)

    projects: list[Project] = Field(default_factory=list)

    experience: list[Experience] = Field(default_factory=list)

    education: list[Education] = Field(default_factory=list)

    achievements: list[str] = Field(default_factory=list)

    claims_to_verify: list[str] = Field(default_factory=list)

    missing_or_unclear: list[str] = Field(default_factory=list)



# PHASE - 02
class RoleSkill(BaseModel):
    name: str = Field(
        description="Name of the required technical skill"
    )

    category: str = Field(
        description="Programming language, framework, database, tool, or concept"
    )

    evidence: str = Field(
        description="Short evidence from the job description"
    )


class RoleAnalysis(BaseModel):

    role_title: str | None = None

    seniority: str | None = None

    role_summary: str

    required_skills: list[RoleSkill] = Field(
        default_factory=list
    )

    preferred_skills: list[RoleSkill] = Field(
        default_factory=list
    )

    responsibilities: list[str] = Field(
        default_factory=list
    )

    technical_domains: list[str] = Field(
        default_factory=list
    )

    experience_requirements: list[str] = Field(
        default_factory=list
    )



# Phase - 03

class AssessmentTarget(BaseModel):

    skill: str

    priority: Literal["high", "medium", "low"]

    assessment_method: Literal[
        "coding",
        "technical_discussion",
        "project_discussion"
    ]

    reason: str

CodingTopic = Literal[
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
    "Dynamic Programming"
]

class InterviewPlan(BaseModel):

    primary_coding_topic: CodingTopic

    secondary_coding_topics: list[str] = Field(
        default_factory=list
    )

    coding_difficulty: Literal[
        "easy", "medium", "hard"
    ]

    coding_time_minutes: Literal[25, 30, 35]
    
    assessment_targets: list[AssessmentTarget] = Field(
        min_length=1
    )

    resume_projects_to_discuss: list[str] = Field(
        default_factory=list
    )

    follow_up_areas: list[str] = Field(
        default_factory=list
    )

    evaluation_dimensions: list[str] = Field(
        min_length=4
    )

    planning_rationale: str