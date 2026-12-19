import json
from langchain_core.messages import (
    SystemMessage,
    HumanMessage
)
# from app.llm import llm
from app.preparation.schemas import InterviewPlan
from pathlib import Path
from app.preparation.llm import preparation_llm
from app.llm_resilience import invoke_structured_or_none, make_structured_runnable


planner_llm = make_structured_runnable(
    preparation_llm,
    InterviewPlan,
    node_name="Interview Planner",
    method="json_schema",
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

    result = invoke_structured_or_none(
        planner_llm,
        messages,
        node_name="Interview Planner",
    )

    if result is None or not hasattr(result, "model_dump"):
        # Deterministic baseline: do not claim this plan is personalized.
        # Question selection remains functional using the existing question bank.
        plan = {
            "primary_coding_topic": "Arrays and Hash Maps",
            "secondary_coding_topics": ["Two Pointers", "Binary Search"],
            "coding_difficulty": "medium",
            "coding_time_minutes": 30,
            "assessment_targets": [
                {
                    "skill": "Data Structures and Algorithms",
                    "priority": "medium",
                    "assessment_method": "coding",
                    "reason": "Generic baseline interview plan; personalization was unavailable.",
                }
            ],
            "resume_projects_to_discuss": [],
            "follow_up_areas": [],
            "evaluation_dimensions": [
                "Code correctness",
                "Algorithmic problem solving",
                "Complexity analysis",
                "Edge-case handling",
                "Technical communication",
            ],
            "planning_rationale": (
                "A generic DSA baseline was selected because the language "
                "model could not generate a personalized interview plan."
            ),
        }
        fallback_used = True
    else:
        plan = result.model_dump()
        fallback_used = False

    plan = normalize_interview_plan(plan, resume_analysis)

    return {
        "interview_plan": plan,
        "interview_plan_fallback_used": fallback_used,
    }