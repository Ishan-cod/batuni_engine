from langchain_core.messages import SystemMessage, HumanMessage

from app.llm import llm
from app.preparation.schemas import RoleAnalysis
from pathlib import Path


role_llm = llm.with_structured_output(
    RoleAnalysis,
    method="json_schema"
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
    result = role_llm.invoke(messages)

    analysis = result.model_dump()
    if role_title:
        analysis["role_title"] = role_title

    return {
        "role_analysis": analysis
    }
