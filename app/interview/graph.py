
import logging

from langgraph.graph import StateGraph, START, END

from app.interview.state import InterviewState
from app.preparation.graph import preparation_graph

from app.question_factory.graph import (
    build_question_factory_graph
)

from app.llm import LLM_MODEL_ID

from app.db.repositories.preparation_repository import (
    PreparationRepository,
    PreparationVersionConfig,
    build_preparation_fingerprint,
)


logger = logging.getLogger(__name__)


# Bump the corresponding version whenever its prompt changes.
PREPARATION_VERSIONS = PreparationVersionConfig(
    llm_model=LLM_MODEL_ID,
    resume_prompt_version="resume-v1",
    role_prompt_version="role-v1",
    planner_prompt_version="planner-v1",
)


def build_interview_graph(
    repository,
    include_drafts: bool = False,
    checkpointer=None,
    preparation_repository=None,
):
    """
    Build the interview preparation + question selection graph.

    Preparation results are cached in Neon PostgreSQL.
    Question selection still executes for every new interview.
    """

    # -----------------------------------
    # DATABASE REPOSITORY
    # -----------------------------------

    if preparation_repository is None:
        from app.db.database import SessionLocal

        preparation_repository = PreparationRepository(
            SessionLocal
        )

    # -----------------------------------
    # PREPARATION WITH CACHE
    # -----------------------------------

    def prepare_with_cache(state: dict) -> dict:

        fingerprint = build_preparation_fingerprint(
            state,
            PREPARATION_VERSIONS,
        )

        # Check for previously completed preparation.
        cached = preparation_repository.get_completed(
            fingerprint.input_fingerprint
        )

        if cached is not None:

            logger.info(
                "Preparation cache HIT: %s",
                fingerprint.input_fingerprint[:12],
            )

            return {
                "preparation_run_id": cached["preparation_run_id"],
                "resume_analysis": cached["resume_analysis"],
                "role_analysis": cached["role_analysis"],
                "interview_plan": cached["interview_plan"],
            }

        logger.info(
            "Preparation cache MISS: %s",
            fingerprint.input_fingerprint[:12],
        )

        # Run the existing preparation graph.
        prepared = preparation_graph.invoke(state)

        outputs = {
            "resume_analysis": prepared.get("resume_analysis"),
            "role_analysis": prepared.get("role_analysis"),
            "interview_plan": prepared.get("interview_plan"),
        }

        # Validate before saving.
        for key, value in outputs.items():
            if not isinstance(value, dict):
                raise RuntimeError(
                    f"Preparation graph did not return a valid {key}"
                )

        # Save all three results atomically.
        preparation_run_id = preparation_repository.save_completed(
            fingerprint,
            outputs,
        )

        logger.info(
            "Preparation results saved: %s",
            fingerprint.input_fingerprint[:12],
        )

        return {
            "preparation_run_id": str(preparation_run_id),
            **outputs,
}

    # -----------------------------------
    # QUESTION FACTORY
    # -----------------------------------

    question_factory = build_question_factory_graph(
        repository=repository,
        include_drafts=include_drafts,
        checkpointer=None,
    )

    # -----------------------------------
    # INTERVIEW GRAPH
    # -----------------------------------

    builder = StateGraph(InterviewState)

    builder.add_node(
        "preparation",
        prepare_with_cache,
    )

    builder.add_node(
        "question_factory",
        question_factory,
    )

    builder.add_edge(
        START,
        "preparation",
    )

    builder.add_edge(
        "preparation",
        "question_factory",
    )

    builder.add_edge(
        "question_factory",
        END,
    )

    return builder.compile(
        checkpointer=checkpointer,
    )
