
from typing import TypedDict, Any, Literal

from app.interview.state import InterviewState


class CandidateInteractionState(
    InterviewState,
    total=False
):

    # Incoming event
    event_type: Literal[
        "candidate_message",
        "code_submitted",
        "finish_interview",
        "time_expired"
    ]

    asked_question_ids: list[str]
    question_history: list[dict[str, Any]]

    current_question_index: int
    max_questions: int
    public_question: dict[str, Any]

    event_id: str

    interview_completed: bool
    final_evaluation_status: str
    final_evaluation: dict[str, Any]
    _restore_checkpoint: bool

    # Candidate input
    candidate_message: str
    current_code: str
    language: str
    submission_id: str

    # Event routing
    event_route: str
    interaction_status: str
    pending_handler: str

    # Intent classification
    last_intent: str
    pending_intent: str

    # Agent response
    assistant_response: str
    llm_fallback_used: bool
    llm_fallback_used: bool

    # newly added state
    execution_analysis: dict[str, Any]
    candidate_visible_result: dict[str, Any]
    interview_id: str
    submission_record_id: str

    # Hint tracking
    hint_level: int
    hints_used: int

    # Interview memory
    conversation_history: list[dict[str, Any]]
    submission_history: list[dict[str, Any]]
    latest_submission: dict[str, Any]

    # Interview termination
    awaiting_end_confirmation: bool
    end_reason: str
