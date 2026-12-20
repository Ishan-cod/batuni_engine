from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class QuestionExampleInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input: str = Field(min_length=1)
    output: str = Field(min_length=1)
    explanation: str = ""


class HiddenTestCaseInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input: str = Field(min_length=1)
    expected_output: str = Field(min_length=1)
    test_case_id: str | None = None


class ExecutionLimitsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    time_limit_ms: int = Field(default=2000, ge=100, le=30000)
    memory_limit_mb: int = Field(default=256, ge=16, le=2048)


class ReferenceSolutionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: str = Field(min_length=1)
    source_code: str = Field(min_length=1)


class QuestionDocumentInput(BaseModel):
    model_config = ConfigDict(
        extra="allow",
        str_strip_whitespace=True,
    )

    question_id: str = Field(
        min_length=3,
        max_length=100,
        pattern=r"^[a-z0-9][a-z0-9._-]*$",
    )

    title: str = Field(min_length=3, max_length=300)

    difficulty: Literal["easy", "medium", "hard"]

    topics: list[str] = Field(min_length=1)

    duration_minutes: int = Field(ge=5, le=240)

    statement: str = Field(min_length=20)

    input_format: str = Field(min_length=1)

    output_format: str = Field(min_length=1)

    constraints: list[str] = Field(default_factory=list)

    examples: list[QuestionExampleInput] = Field(min_length=1)

    supported_languages: list[str] = Field(min_length=1)

    execution_limits: ExecutionLimitsInput = Field(
        default_factory=ExecutionLimitsInput
    )

    hidden_test_cases: list[HiddenTestCaseInput] = Field(
        default_factory=list
    )

    reference_solution: ReferenceSolutionInput | None = None

    expected_approach: str | None = None

    expected_complexity: dict[str, Any] | None = None

    @field_validator("topics", "supported_languages")
    @classmethod
    def clean_lists(cls, values):
        cleaned = list(dict.fromkeys(
            item.strip() for item in values if item.strip()
        ))

        if not cleaned:
            raise ValueError("At least one value is required")

        return cleaned


class AdminCreateQuestionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["draft", "published"] = "draft"

    question: QuestionDocumentInput