from langchain_core.messages import SystemMessage, HumanMessage

# from app.llm import llm
from app.preparation.schemas import ResumeAnalysis
from pathlib import Path
from app.preparation.llm import preparation_llm

# LLM DEFINE
resume_llm = preparation_llm.with_structured_output(
    ResumeAnalysis,
    method="json_schema"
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
    result = resume_llm.invoke(messages)
    return {
        "resume_analysis": result.model_dump()
    }