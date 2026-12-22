
from typing import Any, Annotated, Literal, Union

from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator
from datetime import datetime


class GoogleLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    credential: str = Field(min_length=20)


# ==========================================
# INTERVIEW CREATION
# ==========================================

class CreateInterviewRequest(BaseModel):

    model_config = ConfigDict(extra="forbid")

    # Existing homepage requests remain personalized by default.
    practice_mode: Literal["personalized", "quick"] = "personalized"

    resume_text: str = ""

    target_role: str = Field(min_length=1, max_length=150)

    company_name: str | None = None

    job_description: str | None = None

    difficulty: Literal["easy", "medium", "hard"] = "medium"

    interview_focus: Literal[
        "general",
        "dsa",
        "backend",
        "frontend",
        "full_stack",
    ] = "general"

    @field_validator("resume_text", mode="before")
    @classmethod
    def normalize_resume(cls, value: Any) -> str:
        if value is None:
            return ""
        if not isinstance(value, str):
            raise ValueError("Resume text must be a string")
        return value.strip()

    @field_validator("target_role")
    @classmethod
    def validate_target_role(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Target role cannot be empty")
        return value

    @field_validator("company_name", "job_description")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Field must be a string")
        return value.strip() or None

    @model_validator(mode="after")
    def validate_mode_requirements(self):
        if self.practice_mode == "personalized" and not self.resume_text:
            raise ValueError(
                "Resume text is required for a personalized interview"
            )
        return self


# ==========================================
# INTERVIEW EVENTS
# ==========================================

class CandidateMessageEvent(BaseModel):

    model_config = ConfigDict(extra="forbid")

    event_type: Literal["candidate_message"]

    event_id: str | None = None

    candidate_message: str = Field(min_length=1)

    @field_validator("candidate_message")
    @classmethod
    def validate_message(cls, value: str) -> str:

        value = value.strip()

        if not value:
            raise ValueError("Message cannot be empty")

        return value


class CodeSubmittedEvent(BaseModel):

    model_config = ConfigDict(extra="forbid")

    event_type: Literal["code_submitted"]

    event_id: str | None = None

    submission_id: str | None = None

    current_code: str = Field(min_length=1)

    language: str = Field(min_length=1)

    @field_validator("current_code", "language")
    @classmethod
    def validate_nonempty(cls, value: str) -> str:

        value = value.strip()

        if not value:
            raise ValueError("Field cannot be empty")

        return value


class FinishInterviewEvent(BaseModel):

    model_config = ConfigDict(extra="forbid")

    event_type: Literal["finish_interview"]

    event_id: str | None = None


class TimeExpiredEvent(BaseModel):

    model_config = ConfigDict(extra="forbid")

    event_type: Literal["time_expired"]

    event_id: str | None = None


InterviewEvent = Annotated[
    Union[
        CandidateMessageEvent,
        CodeSubmittedEvent,
        FinishInterviewEvent,
        TimeExpiredEvent,
    ],
    Field(discriminator="event_type")
]


# ==========================================
# PUBLIC QUESTION
# ==========================================

class PublicQuestionResponse(BaseModel):

    model_config = ConfigDict(extra="forbid")

    question_id: str

    version: int

    title: str

    type: str

    difficulty: str

    topics: list[str]

    duration_minutes: int

    statement: str

    input_format: str

    output_format: str

    constraints: list[Any]

    examples: list[dict[str, Any]]

    supported_languages: list[str]

    execution_limits: dict[str, Any]


# ==========================================
# PUBLIC SUBMISSION RESULT
# ==========================================

class PublicDiagnostic(BaseModel):

    test_case_id: str

    status: str

    passed: bool

    stdout: str | None = None

    stderr: str | None = None

    compile_output: str | None = None

    message: str | None = None

    time: Any = None

    memory: Any = None


class SubmissionResultResponse(BaseModel):

    outcome: str

    tests_total: int

    tests_passed: int

    tests_failed: int

    feedback: str

    public_diagnostics: list[PublicDiagnostic] = Field(
        default_factory=list
    )


# ==========================================
# API RESPONSES
# ==========================================

class CreateInterviewResponse(BaseModel):

    session_id: str

    public_question: PublicQuestionResponse

    question_number: int

    max_questions: int

    interaction_status: str


class InterviewEventResponse(BaseModel):

    session_id: str

    interaction_status: str

    assistant_response: str | None = None

    submission_result: SubmissionResultResponse | None = None

    public_question: PublicQuestionResponse | None = None

    question_number: int | None = None

    max_questions: int | None = None

    interview_completed: bool | None = None

    final_evaluation_status: str | None = None



class InterviewResultResponse(BaseModel):

    session_id: str

    status: str

    final_evaluation_status: str

    end_reason: str | None = None

    created_at: datetime | None = None

    completed_at: datetime | None = None

    final_evaluation: dict[str, Any]
