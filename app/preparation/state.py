from typing import TypedDict

class PreparationState(TypedDict, total=False):

    resume_text: str
    target_role: str
    company_name: str
    job_description: str

    resume_analysis: dict

    role_analysis: dict

    interview_plan: dict

    resume_analysis_fallback_used: bool
    role_analysis_fallback_used: bool
    interview_plan_fallback_used: bool
