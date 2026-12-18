from langgraph.graph import StateGraph, START, END

from app.interaction.state import CandidateInteractionState

from app.interaction.event_router import event_router_node
from app.interaction.intent_classifier import intent_classifier_node

from app.interaction.hint_agent import hint_agent_node
from app.interaction.clarification_agent import clarification_agent_node
from app.interaction.discussion_agent import discussion_agent_node

from app.interaction.judge0_runner import build_judge0_runner
from app.interaction.submission_result_interpreter import (
    submission_result_interpreter_node
)
from app.interaction.submission_feedback_agent import (
    submission_feedback_agent_node
)

from app.interaction.final_evaluator import final_evaluator_node
from app.interaction.interview_response_agent import (
    interview_response_agent_node
)
from app.interaction.end_confirmation import (
    end_confirmation_request_node,
    end_confirmation_handler_node,
)
from app.interaction.continuation_controller import (
    continuation_controller_node
)

# -----------------------------------
# EVENT ROUTING
# -----------------------------------

def route_after_event(state: dict) -> str:

    routes = {
        "intent_classifier": "intent_classifier",
        "judge0_runner": "judge0_runner",
        "final_evaluator": "final_evaluator",
    }

    return routes.get(
        state.get("event_route"),
        "event_pending"
    )


def route_from_start(state: dict) -> str:
    if state.get("_restore_checkpoint"):
        return "restore_checkpoint"

    return "event_router"


def restore_checkpoint_node(state: dict) -> dict:
    """Bootstrap a restored thread without processing an interview event."""
    return {
        "_restore_checkpoint": False,
    }



def route_after_confirmation(state: dict) -> str:

    if state.get("last_intent") == "confirm_end_interview":
        return "final_evaluator"

    if state.get("last_intent") == "cancel_end_interview":
        return "end"

    raise ValueError("Unexpected confirmation intent")


def route_after_intent(state: dict) -> str:

    intent = state.get("last_intent")

    routes = {
        "hint_request": "hint_agent",
        "problem_clarification": "clarification_agent",
        "repeat_question": "clarification_agent",

        "approach_discussion": "discussion_agent",
        "code_discussion": "discussion_agent",
        "complexity_question": "discussion_agent",

        "general_question": "interview_response_agent",
        "unrelated": "interview_response_agent",

        "end_interview_request": "end_confirmation_request",
        "confirm_end_interview": "end_confirmation_handler",
        "cancel_end_interview": "end_confirmation_handler",
        "next_question_request": "continuation_controller",
    }

    return routes.get(intent, "intent_pending")

# -----------------------------------
# FALLBACK NODES
# -----------------------------------

def event_pending_node(state: dict) -> dict:

    return {
        "interaction_status": "event_handler_pending",
        "pending_handler": state.get("event_route", "")
    }


def intent_pending_node(state: dict) -> dict:

    return {
        "interaction_status": "intent_handler_pending",
        "pending_intent": state.get("last_intent", "")
    }


def build_submission_persistence_node(submission_repository):

    def submission_persistence_node(state: dict) -> dict:
        interview_id = state.get("interview_id")
        latest_submission = state.get("latest_submission")
        execution_analysis = state.get("execution_analysis")
        candidate_visible_result = state.get("candidate_visible_result")

        if not interview_id:
            raise ValueError("interview_id is missing from interaction state")

        if not latest_submission:
            raise ValueError("Latest submission is missing during persistence")

        if not execution_analysis:
            raise ValueError("Execution analysis is missing during persistence")

        if not candidate_visible_result:
            raise ValueError(
                "Candidate-visible result is missing during persistence"
            )

        source_code = state.get("current_code")

        if not source_code:
            submission_id = latest_submission.get("submission_id")

            for history_item in reversed(state.get("submission_history", [])):
                if history_item.get("submission_id") == submission_id:
                    source_code = history_item.get("source_code")
                    break

        if not source_code:
            raise ValueError("Source code is missing during submission persistence")

        submission_to_save = {
            **latest_submission,
            "source_code": source_code,
        }

        record_id = submission_repository.save_submission(
            interview_id=interview_id,
            submission=submission_to_save,
            execution_analysis=execution_analysis,
            candidate_visible_result=candidate_visible_result,
        )

        return {
            "submission_record_id": str(record_id),
        }

    return submission_persistence_node

# -----------------------------------
# GRAPH BUILDER
# -----------------------------------

def build_interaction_graph(
    checkpointer=None,
    judge0_client=None,
    submission_repository=None,
):

    if judge0_client is None:
        raise ValueError("Judge0 client is required")

    builder = StateGraph(CandidateInteractionState)

    # Event and intent nodes
    builder.add_node("event_router", event_router_node)
    builder.add_node("intent_classifier", intent_classifier_node)
    builder.add_node("submission_feedback_agent", submission_feedback_agent_node)

    # Candidate interaction agents
    builder.add_node("hint_agent", hint_agent_node)
    builder.add_node("clarification_agent", clarification_agent_node)
    builder.add_node("discussion_agent", discussion_agent_node)
    builder.add_node("final_evaluator", final_evaluator_node)
    builder.add_node("interview_response_agent",interview_response_agent_node)
    builder.add_node("end_confirmation_request", end_confirmation_request_node)
    builder.add_node("end_confirmation_handler", end_confirmation_handler_node)
    builder.add_node("continuation_controller", continuation_controller_node)
    builder.add_node("restore_checkpoint", restore_checkpoint_node)

    # Code execution pipeline
    builder.add_node(
        "judge0_runner",
        build_judge0_runner(judge0_client)
    )

    builder.add_node(
        "submission_result_interpreter",
        submission_result_interpreter_node
    )

    if submission_repository is not None:
        builder.add_node(
            "submission_persistence",
            build_submission_persistence_node(submission_repository),
        )

    # Fallbacks
    builder.add_node("event_pending", event_pending_node)
    builder.add_node("intent_pending", intent_pending_node)

    # Entry
    builder.add_conditional_edges(
        START,
        route_from_start,
        {
            "restore_checkpoint": "restore_checkpoint",
            "event_router": "event_router",
        },
    )

    builder.add_edge("restore_checkpoint", END)     

    # Event routing
    builder.add_conditional_edges(
        "event_router",
        route_after_event,
        {
            "intent_classifier": "intent_classifier",
            "judge0_runner": "judge0_runner",
            "final_evaluator": "final_evaluator",
            "event_pending": "event_pending",
        }
    )

    # Intent routing
    builder.add_conditional_edges(
        "intent_classifier",
        route_after_intent,
        {
            "hint_agent": "hint_agent",
            "clarification_agent": "clarification_agent",
            "discussion_agent": "discussion_agent",
            "interview_response_agent": "interview_response_agent",

            "end_confirmation_request": "end_confirmation_request",
            "end_confirmation_handler": "end_confirmation_handler",

            "continuation_controller": "continuation_controller",

            "intent_pending": "intent_pending",
        }
    )

    # Candidate interaction responses
    builder.add_edge("hint_agent", END)
    builder.add_edge("clarification_agent", END)
    builder.add_edge("discussion_agent", END)
    builder.add_edge("continuation_controller", END)

    # Submission execution pipeline
    builder.add_edge(
        "judge0_runner",
        "submission_result_interpreter"
    )


    if submission_repository is not None:
        builder.add_edge(
            "submission_result_interpreter",
            "submission_persistence",
        )

        builder.add_edge(
            "submission_persistence",
            "submission_feedback_agent",
        )
    else:
        builder.add_edge(
            "submission_result_interpreter",
            "submission_feedback_agent",
        )


    builder.add_edge(
        "submission_feedback_agent",
        END
    )
    builder.add_edge("final_evaluator", END)
    builder.add_edge("interview_response_agent", END)
    # Ask candidate for confirmation.
    builder.add_edge("end_confirmation_request", END)

    # Handle yes/no.
    builder.add_conditional_edges("end_confirmation_handler",
        route_after_confirmation,
        {
            "final_evaluator": "final_evaluator",
            "end": END,
        }
    )

    # Fallbacks
    builder.add_edge("event_pending", END)
    builder.add_edge("intent_pending", END)

    return builder.compile(
        checkpointer=checkpointer
    )
