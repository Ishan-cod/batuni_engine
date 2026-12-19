from langchain_core.messages import SystemMessage, HumanMessage

from app.llm import llm
from app.preparation.schemas import RoleAnalysis
from pathlib import Path
from app.llm_resilience import invoke_structured_or_none, make_structured_runnable


role_llm = make_structured_runnable(
    llm,
    RoleAnalysis,
    node_name="Role Analyzer",
    method="json_schema",
)

system_prompt_path = Path("app/prompts/role_analyzer_prompt.txt")
SYSTEM_PROMPT = system_prompt_path.read_text(encoding="utf-8")


def role_analyzer_node(state: dict) -> dict:

    role_title = state.get("target_role", "").strip()

    company_name = state.get("company_name", "").strip()

    job_description = state.get(
        "job_description", ""
    ).strip()

    if not role_title and not job_description:
        raise ValueError(
            "Role title or job description is required."
        )

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(
            content=f"""
            TARGET ROLE:
            {role_title or "Not specified"}

            COMPANY:
            {company_name or "Not specified"}

            JOB DESCRIPTION:
            {job_description or "Not provided"}
            
            Analyze this role.
            """
        )
    ]
    result = invoke_structured_or_none(
        role_llm,
        messages,
        node_name="Role Analyzer",
    )

    if result is None or not hasattr(result, "model_dump"):
        analysis = {
            "role_title": role_title or None,
            "seniority": None,
            "role_summary": (
                "Automated role analysis was unavailable. The interview will "
                "proceed using a general technical baseline."
            ),
            "required_skills": [],
            "preferred_skills": [],
            "responsibilities": [],
            "technical_domains": [],
            "experience_requirements": [],
        }
        return {"role_analysis": analysis, "role_analysis_fallback_used": True}

    analysis = result.model_dump()
    if role_title:
        analysis["role_title"] = role_title

    return {
        "role_analysis": analysis,
        "role_analysis_fallback_used": False,
    }
