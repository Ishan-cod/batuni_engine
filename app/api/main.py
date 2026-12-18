import json
import os
import logging

from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, status

from app.api.schemas import (
    CreateInterviewRequest,
    CreateInterviewResponse,
    InterviewEvent,
    InterviewEventResponse,
    PublicQuestionResponse,
    SubmissionResultResponse,
)

from app.question_bank.question_repository import (
    JsonQuestionRepository
)

from app.interaction.judge0_client import (
    Judge0Client
)

from app.interview.session_manager import (
    InterviewSessionManager
)
from fastapi.middleware.cors import CORSMiddleware

from fastapi.responses import StreamingResponse
from app.interview.session_manager import (
    InterviewSessionManager,
    InterviewBusyError,
)
from datetime import timedelta
from uuid import UUID

from livekit.api import (
    AccessToken,
    RoomAgentDispatch,
    RoomConfiguration,
    VideoGrants,
)


# ==========================================
# CONFIGURATION
# ==========================================

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")


LANGUAGE_ENV = {
    "cpp17": "JUDGE0_CPP17_ID",
    "python3": "JUDGE0_PYTHON3_ID",
    "java17": "JUDGE0_JAVA17_ID",
}


def build_dependencies():

    # judge0_url = os.getenv("JUDGE0_URL")
    judge0_url = os.getenv("ONLINE_COMPILER_URL")

    # auth_token = os.getenv("JUDGE0_AUTH_TOKEN")
    auth_token = os.getenv("ONLINE_COMPILER_API")

    if not judge0_url:
        raise RuntimeError("JUDGE0_URL is missing")

    if not auth_token:
        raise RuntimeError("JUDGE0_AUTH_TOKEN is missing")

    language_ids = {
        language: int(os.environ[env_name])
        for language, env_name in LANGUAGE_ENV.items()
        if os.environ.get(env_name)
    }

    if not language_ids:
        raise RuntimeError(
            "No Judge0 language IDs configured"
        )

    repository = JsonQuestionRepository(
        PROJECT_ROOT / "app/question_bank/questions.seed.json"
    )

    judge0_client = Judge0Client(
        base_url=judge0_url,
        language_ids=language_ids,
        auth_token=auth_token,
    )

    manager = InterviewSessionManager(
        repository=repository,
        judge0_client=judge0_client,
        include_drafts=False,
        max_questions=3,
    )

    return manager, judge0_client


# ==========================================
# APPLICATION LIFECYCLE
# ==========================================

@asynccontextmanager
async def lifespan(app: FastAPI):

    logger.info("Initializing AI-VUE...")

    manager, judge0_client = build_dependencies()

    app.state.session_manager = manager
    app.state.judge0_client = judge0_client

    logger.info("AI-VUE initialized successfully")

    yield

    logger.info("Shutting down AI-VUE...")

    judge0_client.close()


app = FastAPI(
    title="AI-VUE API",
    description="AI-powered technical interview platform",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://bigohn.vercel.app/"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ==========================================
# HELPERS
# ==========================================

def get_session_manager(request: Request):

    manager = getattr(
        request.app.state,
        "session_manager",
        None
    )

    if manager is None:
        raise HTTPException(
            status_code=503,
            detail="Interview service is unavailable"
        )

    return manager


# ==========================================
# LIVEKIT VOICE SESSION
# ==========================================



LIVEKIT_AGENT_NAME = "aivue-voice"
@app.post("/api/interviews/{session_id}/voice-token")
def create_voice_session_token(
    session_id: str,
    request: Request,
):
    manager = get_session_manager(request)

    # Validate the interview ID.
    try:
        interview_uuid = UUID(session_id)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid interview ID",
        )

    # Only allow voice sessions for existing, unfinished interviews.
    interview = manager.interview_repository.get_interview_restore_data(
        str(interview_uuid)
    )

    if interview is None:
        raise HTTPException(
            status_code=404,
            detail="Interview not found",
        )

    if interview["status"] not in {"ready", "active"}:
        raise HTTPException(
            status_code=409,
            detail="This interview is not available for voice sessions",
        )

    # Read LiveKit credentials exclusively from backend environment.
    livekit_url = os.getenv("LIVEKIT_URL")
    livekit_api_key = os.getenv("LIVEKIT_API_KEY")
    livekit_api_secret = os.getenv("LIVEKIT_API_SECRET")

    if not all([
        livekit_url,
        livekit_api_key,
        livekit_api_secret,
    ]):
        raise HTTPException(
            status_code=503,
            detail="LiveKit is not configured",
        )

    # Deterministic room and candidate identity for this interview.
    room_name = f"aivue-{interview_uuid.hex}"
    identity = f"candidate-{interview_uuid.hex}"

    # Dispatch only the voice worker. No LLM or interview agent.
    room_config = RoomConfiguration(
        agents=[
            RoomAgentDispatch(
                agent_name=LIVEKIT_AGENT_NAME,
                metadata=json.dumps({
                    "interview_id": str(interview_uuid),
                }),
            )
        ]
    )

    grants = VideoGrants(
        room_join=True,
        room=room_name,

        # TTS-only milestone: candidate cannot publish microphone audio yet.
        can_publish=False,
        can_subscribe=True,
        can_publish_data=True,
    )

    token = (
        AccessToken(
            livekit_api_key,
            livekit_api_secret,
        )
        .with_identity(identity)
        .with_name("Candidate")
        .with_grants(grants)
        .with_room_config(room_config)
        .with_ttl(timedelta(hours=2))
        .to_jwt()
    )

    return {
        "server_url": livekit_url,
        "token": token,
        "room_name": room_name,
        "identity": identity,
    }



def serialize_event_response(
    session_id: str,
    event_type: str,
    result: dict,
) -> InterviewEventResponse:

    # Never serialize the complete LangGraph state.
    # It contains internal question and evaluation data.

    response_data = {
        "session_id": session_id,

        "interaction_status": result.get(
            "interaction_status",
            "unknown"
        ),

        "assistant_response": (
            result.get("assistant_response")
            or result.get("message")
        ),

        "interview_completed": result.get(
            "interview_completed"
        ),

        "final_evaluation_status": result.get(
            "final_evaluation_status"
        ),
    }

    # Only expose question data when a new question
    # has actually been selected.
    if result.get("interaction_status") == "next_question_ready":

        response_data["public_question"] = (
            result.get("public_question")
        )

        response_data["question_number"] = (
            result.get("question_number")
        )

        response_data["max_questions"] = (
            result.get("max_questions")
        )

    # A candidate message may leave an earlier execution
    # result in the checkpoint. Only expose submission
    # results for an actual code submission.
    if event_type == "code_submitted":

        visible = result.get(
            "candidate_visible_result"
        )

        if visible:

            response_data["submission_result"] = {
                "outcome": visible.get("outcome"),
                "tests_total": visible.get("tests_total"),
                "tests_passed": visible.get("tests_passed"),
                "tests_failed": visible.get("tests_failed"),
                "feedback": visible.get("feedback"),
                "public_diagnostics": visible.get(
                    "public_diagnostics", []
                ),
            }

    return InterviewEventResponse.model_validate(
        response_data
    )


# ==========================================
# HEALTH
# ==========================================

@app.get("/health")
def health():

    return {
        "status": "healthy",
        "application": "AI-VUE",
    }


# ==========================================
# CREATE INTERVIEW
# ==========================================

@app.post(
    "/api/interviews",
    response_model=CreateInterviewResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_interview(
    payload: CreateInterviewRequest,
    request: Request,
):

    manager = get_session_manager(request)

    try:

        result = manager.start_interview(
            payload.model_dump(exclude_none=True)
        )

        return CreateInterviewResponse.model_validate(
            result
        )

    except ValueError as exc:

        raise HTTPException(
            status_code=422,
            detail=str(exc)
        )

    except Exception:

        logger.exception("Interview creation failed")

        raise HTTPException(
            status_code=500,
            detail="Failed to create interview"
        )


# ==========================================
# RESTORE INTERVIEW TRANSCRIPT
# ==========================================

@app.get("/api/interviews/{session_id}/messages")
def get_interview_messages(
    session_id: str,
    request: Request,
):
    """Return the candidate-visible transcript for an interview."""

    manager = get_session_manager(request)

    try:
        interview = manager.interview_repository.get_interview_restore_data(
            session_id
        )
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=404,
            detail="Interview not found",
        )

    if interview is None:
        raise HTTPException(
            status_code=404,
            detail="Interview not found",
        )

    history = manager.interaction_repository.get_conversation_history(
        session_id
    )

    visible_messages = []

    for index, item in enumerate(history, start=1):
        if not isinstance(item, dict):
            continue

        role = item.get("role")
        content = item.get("content")

        # Never expose internal/system messages through the transcript API.
        if role not in {"candidate", "assistant"}:
            continue

        if not isinstance(content, str) or not content.strip():
            continue

        visible_messages.append({
            "id": f"{session_id}:{index}",
            "sequence": index,
            "role": role,
            "content": content,
        })

    return {
        "session_id": session_id,
        "messages": visible_messages,
    }


# ==========================================
# PROCESS INTERVIEW EVENT
# ==========================================

def encode_sse(payload: dict) -> str:
    """
    Encode one event as a Server-Sent Event frame.
    """
    return (
        f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
    )


@app.post("/api/interviews/{session_id}/events/stream")
def stream_interview_event(
    session_id: str,
    payload: InterviewEvent,
    request: Request,
):

    manager = get_session_manager(request)

    event = payload.model_dump(exclude_none=True)

    # Validate before returning HTTP 200.
    try:
        manager.validate_event(
            session_id=session_id,
            event=event,
        )

    except ValueError as exc:

        message = str(exc)

        error_status = (
            404 if "not found" in message.lower()
            else 400
        )

        raise HTTPException(
            status_code=error_status,
            detail=message,
        )

    def event_generator():

        try:

            for item in manager.stream_event(
                session_id=session_id,
                event=event,
            ):

                # Never send raw LangGraph state to the client.
                if item["type"] == "complete":

                    response = serialize_event_response(
                        session_id=session_id,
                        event_type=payload.event_type,
                        result=item["result"],
                    )

                    yield encode_sse({
                        "type": "complete",
                        "turn_id": item["turn_id"],
                        "data": response.model_dump(mode="json"),
                    })

                else:
                    yield encode_sse(item)

        except ValueError as exc:

            yield encode_sse({
                "type": "error",
                "message": str(exc),
            })

        except Exception:

            logger.exception(
                "Streaming interview event failed"
            )

            yield encode_sse({
                "type": "error",
                "message": "An error occurred while processing your request.",
            })

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )




@app.post(
    "/api/interviews/{session_id}/events",
    response_model=InterviewEventResponse,
)
def process_interview_event(
    session_id: str,
    payload: InterviewEvent,
    request: Request,
):

    manager = get_session_manager(request)

    event = payload.model_dump(
        exclude_none=True
    )

    try:

        result = manager.process_event(
            session_id=session_id,
            event=event,
        )

        return serialize_event_response(
            session_id=session_id,
            event_type=payload.event_type,
            result=result,
        )

    except InterviewBusyError as exc:
        raise HTTPException(
            status_code=409,
            detail=str(exc),
        )


    except ValueError as exc:

        message = str(exc)

        error_status = (
            404 if "not found" in message.lower()
            else 400
        )

        raise HTTPException(
            status_code=error_status,
            detail=message,
        )

    except Exception:

        logger.exception(
            "Interview event processing failed"
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to process interview event"
        )


@app.get("/api/interviews/{session_id}/messages")
def get_interview_messages(
    session_id: str,
    request: Request,
):
    """Return the candidate-visible interview transcript."""

    manager = get_session_manager(request)

    try:
        interview = manager.interview_repository.get_interview_restore_data(
            session_id
        )
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=404,
            detail="Interview not found",
        )

    if interview is None:
        raise HTTPException(
            status_code=404,
            detail="Interview not found",
        )

    history = manager.interaction_repository.get_conversation_history(
        session_id
    )

    messages = []

    for index, item in enumerate(history, start=1):
        if not isinstance(item, dict):
            continue

        role = item.get("role")
        content = item.get("content")

        if role not in {"candidate", "assistant"}:
            continue

        if not isinstance(content, str) or not content.strip():
            continue

        messages.append({
            "id": f"{session_id}:{index}",
            "sequence": index,
            "role": role,
            "content": content,
        })

    return {
        "session_id": session_id,
        "messages": messages,
    }