from langchain_core.messages import SystemMessage, HumanMessage

# from app.llm import llm
from app.preparation.schemas import ResumeAnalysis
from pathlib import Path
from app.preparation.llm import preparation_llm
from app.llm_resilience import invoke_structured_or_none, make_structured_runnable

# LLM DEFINE
resume_llm = make_structured_runnable(
    preparation_llm,
    ResumeAnalysis,
    node_name="Resume Analyzer",
    method="json_schema",
)


system_prompt_path = Path("app/prompts/resume_analyer_prompt.txt")
SYSTEM_PROMPT = system_prompt_path.read_text(encoding="utf-8")


def resume_analyzer_node(state: dict) -> dict:
    resume_text = state.get("resume_text", "").strip()
    if not resume_text:
        raise ValueError("Resume text is empty")
    
    messages = [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(
            content=f"""
            Analyze the following resume:

            {resume_text}
            """
        )
    ]
    result = invoke_structured_or_none(
        resume_llm,
        messages,
        node_name="Resume Analyzer",
    )

    if result is None or not hasattr(result, "model_dump"):
        # Preserve the original resume in interview state; do not invent
        # extracted skills, projects, or experience. Planning can continue
        # with a generic baseline.
        analysis = {
            "candidate_name": None,
            "professional_summary": (
                "Automated resume analysis was unavailable. No resume claims "
                "were inferred; use the interview itself as the evidence source."
            ),
            "skills": [],
            "projects": [],
            "experience": [],
            "education": [],
            "achievements": [],
            "claims_to_verify": [],
            "missing_or_unclear": [
                "Resume analysis unavailable because the language model did not return a valid result."
            ],
        }
        return {"resume_analysis": analysis, "resume_analysis_fallback_used": True}

    return {
        "resume_analysis": result.model_dump(),
        "resume_analysis_fallback_used": False,
    }