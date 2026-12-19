from typing import TypedDict, Any


class InterviewState(TypedDict, total=False):

    # Initial frontend input
    resume_text: str
    target_role: str
    company_name: str
    job_description: str

    # Preparation record
    preparation_run_id: str

    # Preparation Subgraph outputs
    resume_analysis: dict[str, Any]
    role_analysis: dict[str, Any]
    interview_plan: dict[str, Any]

    resume_analysis_fallback_used: bool
    role_analysis_fallback_used: bool
    interview_plan_fallback_used: bool

    # Question Factory outputs
    retrieved_questions: list[dict[str, Any]]
    retrieval_metadata: dict[str, Any]

    selected_question: dict[str, Any]
    selection_metadata: dict[str, Any]

    public_question: dict[str, Any]