import json
from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)
# from app.llm import llm
from app.preparation.schemas import InterviewPlan
from pathlib import Path
from app.preparation.llm import preparation_llm


planner_llm = preparation_llm.with_structured_output(
    InterviewPlan,
    method="json_schema"
)

system_prompt_path = (
    Path(__file__).resolve().parents[1]
    / "prompts"
    / "interview_planner_prompt.txt"
)

SYSTEM_PROMPT = system_prompt_path.read_text(
    encoding="utf-8"
)

def normalize_interview_plan(
    plan: dict,
    resume_analysis: dict
) -> dict:

    available_projects = [
        project["name"]
        for project in resume_analysis.get("projects", [])
        if project.get("name")
    ]

    selected_projects = []

    for mentioned in plan.get(
        "resume_projects_to_discuss", []
    ):
        for actual_name in available_projects:
            if actual_name.lower() in mentioned.lower():
                if actual_name not in selected_projects:
                    selected_projects.append(actual_name)

    plan["resume_projects_to_discuss"] = selected_projects[:3]

    for target in plan.get("assessment_targets", []):

        skill = target["skill"].lower()

        if any(word in skill for word in [
            "rest api",
            "api design",
            "database",
            "sql",
            "backend",
            "networking",
            "system design"
        ]):
            target["assessment_method"] = "technical_discussion"

        elif any(word in skill for word in [
            "data structures",
            "algorithm",
            "dsa"
        ]):
            target["assessment_method"] = "coding"

        elif any(word in skill for word in [
            "project",
            "collaboration",
            "integration"
        ]):
            target["assessment_method"] = "project_discussion"

    if not plan.get("evaluation_dimensions"):
        plan["evaluation_dimensions"] = [
            "Code correctness",
            "Problem-solving approach",
            "Time complexity",
            "Space complexity",
            "Edge-case handling",
            "Code quality",
            "Communication"
        ]

    return plan

def interview_planner_node(state: dict) -> dict:

    resume_analysis = state.get("resume_analysis")
    role_analysis = state.get("role_analysis")

    if not resume_analysis:
        raise ValueError("Resume analysis is missing")
    if not role_analysis:
        raise ValueError("Role analysis is missing")

    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(
            content=f"""
            CANDIDATE RESUME ANALYSIS:
            {json.dumps(
                resume_analysis,
                indent=2,
                ensure_ascii=False
            )}

            JOB ROLE ANALYSIS:
            {json.dumps(
                role_analysis,
                indent=2,
                ensure_ascii=False
            )}

            Create the interview strategy.
            """
        )
    ]

    result = planner_llm.invoke(messages)
    plan = result.model_dump()

    plan = normalize_interview_plan(
        plan,
        resume_analysis
    )

    return {
        "interview_plan": plan
    }