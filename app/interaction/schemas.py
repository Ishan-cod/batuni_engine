from typing import Literal
from pydantic import BaseModel, Field


class IntentClassification(BaseModel):

    intent: Literal[
        "hint_request",
        "problem_clarification",
        "approach_discussion",
        "code_discussion",
        "complexity_question",
        "repeat_question",
        "end_interview_request",
        "confirm_end_interview",
        "cancel_end_interview",
        "next_question_request",
        "general_question",
        "unrelated"
    ] = Field(
        description="The intent expressed by the candidate."
    )