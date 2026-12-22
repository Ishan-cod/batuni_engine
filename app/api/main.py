import json
import os
import logging

from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, status, Depends

from app.api.schemas import (
    CreateInterviewRequest,
    CreateInterviewResponse,
    InterviewEvent,
    InterviewEventResponse,
    PublicQuestionResponse,
    SubmissionResultResponse,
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

from app.api.schemas import (
    CreateInterviewRequest,
    CreateInterviewResponse,
    InterviewEvent,
    InterviewEventResponse,
    InterviewResultResponse,
    PublicQuestionResponse,
    SubmissionResultResponse,
)
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.question_bank.admin_schemas import AdminCreateQuestionRequest
from app.question_factory.topic_mapping import normalize_topic

from app.api.schemas import GoogleLoginRequest
from app.auth import (
    create_access_token,
    get_current_user,
    verify_google_credential,
)
from app.db.database import SessionLocal
from app.db.models.user import User
from app.db.repositories.user_repository import UserRepository
from app.db.repositories.question_repository import DatabaseQuestionRepository
from app.question_bank.question_validation import (
    QuestionValidationError,
    validate_question_data,
    validate_question_for_publication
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

    # Question Factory reads the versioned question bank from PostgreSQL.
    repository = DatabaseQuestionRepository(SessionLocal)

    judge0_client = Judge0Client(
        base_url=judge0_url,
        language_ids=language_ids,
        auth_token=auth_token,
    )




    app_environment = os.getenv(
        "AI_VUE_ENV",
        "production",
    ).strip().lower()

    include_drafts = (
        os.getenv(
            "AI_VUE_INCLUDE_DRAFTS",
            "false",
        ).strip().lower()
        in {"1", "true", "yes"}
    )

    test_allowlist = os.getenv(
        "QUESTION_TEST_ALLOWLIST",
        "",
    ).strip()

    if include_drafts:

        if app_environment not in {
            "local",
            "development",
            "test",
        }:
            raise RuntimeError(
                "AI_VUE_INCLUDE_DRAFTS can only be enabled "
                "in local, development, or test environments."
            )

        if not test_allowlist:
            raise RuntimeError(
                "Set QUESTION_TEST_ALLOWLIST to explicit "
                "question IDs before enabling drafts."
            )

    manager = InterviewSessionManager(
        repository=repository,
        judge0_client=judge0_client,
        include_drafts=include_drafts,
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
        "https://bigohn.vercel.app"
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


def require_owned_interview(manager, session_id: str, current_user: User) -> dict:
    """Return an interview only when it belongs to the authenticated user."""
    try:
        interview = manager.interview_repository.get_interview_restore_data(session_id)
    except (ValueError, TypeError):
        interview = None

    if interview is None or interview.get("user_id") != str(current_user.id):
        raise HTTPException(status_code=404, detail="Interview not found")
    return interview


# ==========================================
# GOOGLE AUTHENTICATION
# ==========================================

@app.post("/api/auth/google")
def google_login(payload: GoogleLoginRequest):
    try:
        claims = verify_google_credential(payload.credential)
        user = UserRepository(SessionLocal).get_or_create_google_user(claims)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid Google credential") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception:
        logger.exception("Google sign-in failed")
        raise HTTPException(status_code=502, detail="Could not verify Google sign-in")

    return {
        "access_token": create_access_token(user.id),
        "token_type": "bearer",
        "user": {
            "id": str(user.id),
            "email": user.email,
            "name": user.name,
            "picture": user.picture,
        },
    }


@app.get("/api/auth/me")
def get_my_profile(current_user: User = Depends(get_current_user)):
    return {
        "id": str(current_user.id),
        "email": current_user.email,
        "name": current_user.name,
        "picture": current_user.picture,
    }


@app.get("/api/users/me/interviews")
def list_my_interviews(
    request: Request,
    current_user: User = Depends(get_current_user),
):
    manager = get_session_manager(request)
    return {"interviews": manager.interview_repository.list_for_user(current_user.id)}


@app.get("/api/interviews/{session_id}/restore")
def restore_interview_workspace(
    session_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Restore candidate-safe workspace state from PostgreSQL."""
    manager = get_session_manager(request)
    interview = require_owned_interview(manager, session_id, current_user)

    if interview.get("status") not in {"ready", "active"}:
        raise HTTPException(
            status_code=409,
            detail="Only an in-progress interview can be resumed.",
        )

    try:
        return manager.get_workspace_restore_data(session_id)
    except InterviewBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Could not restore interview workspace %s", session_id)
        raise HTTPException(
            status_code=500,
            detail="Could not restore this interview workspace.",
        ) from exc


# ==========================================
# QUESTION BANK ADMIN
# ==========================================

def require_question_admin(current_user: User):

    allowed_emails = {
        email.strip().lower()
        for email in os.getenv(
            "QUESTION_ADMIN_EMAILS", ""
        ).split(",")
        if email.strip()
    }

    if not allowed_emails:
        raise HTTPException(
            status_code=503,
            detail="Question admin is not configured.",
        )

    if current_user.email.lower() not in allowed_emails:
        raise HTTPException(
            status_code=403,
            detail="You are not allowed to manage questions.",
        )


@app.get("/api/admin/questions/access")
def check_question_admin_access(
    current_user: User = Depends(get_current_user),
):
    require_question_admin(current_user)
    return {"allowed": True}


@app.post(
    "/api/admin/questions",
    status_code=status.HTTP_201_CREATED,
)
def create_question(
    payload: AdminCreateQuestionRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
):

    require_question_admin(current_user)

    question = payload.question.model_dump(exclude_none=True)


    if payload.status == "published":

        judge0_client = getattr(
            request.app.state,
            "judge0_client",
            None,
        )

        if judge0_client is None:
            raise HTTPException(
                status_code=503,
                detail="Judge0 is unavailable; this question cannot be published.",
            )

        try:
            validate_question_for_publication(question)

        except QuestionValidationError as exc:
            raise HTTPException(
                status_code=422,
                detail=f"Question is not publication-ready: {exc}",
            ) from exc

        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail=f"Invalid question data: {exc}",
            ) from exc

        except Exception as exc:
            logger.exception(
                "Judge0 could not validate question %s",
                question.get("question_id"),
            )

            raise HTTPException(
                status_code=503,
                detail=(
                    "Judge0 validation is temporarily unavailable; "
                    "question was not published."
                ),
            ) from exc

        question.pop("test_input_candidates", None)



    # Convert topics to the same tags used by Question Factory.
    normalized_topics = []

    for topic in question["topics"]:
        normalized_topics.extend(normalize_topic(topic))

    question["topics"] = list(dict.fromkeys(normalized_topics))

    repository = DatabaseQuestionRepository(SessionLocal)

    try:
        saved = repository.create_next_version(
            question,
            status=payload.status,
        )

    except IntegrityError as exc:
        logger.exception("Question version insertion failed")
        raise HTTPException(
            status_code=409,
            detail="Could not create this question version.",
        ) from exc

    except SQLAlchemyError as exc:
        logger.exception("Question database write failed")
        raise HTTPException(
            status_code=503,
            detail="Question database is temporarily unavailable.",
        ) from exc

    logger.info(
        "Question created: %s v%s (%s)",
        saved["question_id"],
        saved["version"],
        saved["status"],
    )

    return {
        "question_id": saved["question_id"],
        "version": saved["version"],
        "status": saved["status"],
        "title": saved["title"],
        "topics": saved["topics"],
        "message": (
            "Question saved and available to the Question Factory."
            if saved["status"] == "published"
            else "Question saved as draft."
        ),
    }


# ==========================================
# LIVEKIT VOICE SESSION
# ==========================================



LIVEKIT_AGENT_NAME = "aivue-voice"
@app.post("/api/interviews/{session_id}/voice-token")
def create_voice_session_token(
    session_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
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

    # Only the interview owner may create its LiveKit voice token.
    interview = require_owned_interview(manager, str(interview_uuid), current_user)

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

        can_publish=True,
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
    current_user: User = Depends(get_current_user),
):

    manager = get_session_manager(request)

    try:

        result = manager.start_interview(
            payload.model_dump(exclude_none=True),
            user_id=str(current_user.id),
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
    current_user: User = Depends(get_current_user),
):
    """Return the candidate-visible transcript for an interview."""

    manager = get_session_manager(request)

    require_owned_interview(manager, session_id, current_user)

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


@app.get(
    "/api/interviews/{session_id}/result",
    response_model=InterviewResultResponse,
)
def get_interview_result(
    session_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    manager = get_session_manager(request)

    interview = require_owned_interview(manager, session_id, current_user)

    final_evaluation = interview.get("final_evaluation")

    if (
        interview.get("status") != "completed"
        or interview.get("final_evaluation_status") != "completed"
        or not isinstance(final_evaluation, dict)
    ):
        raise HTTPException(
            status_code=409,
            detail="Interview evaluation is not ready yet.",
        )

    return InterviewResultResponse.model_validate({
        "session_id": interview["id"],
        "status": interview["status"],
        "final_evaluation_status": interview["final_evaluation_status"],
        "end_reason": interview.get("end_reason"),
        "created_at": interview.get("created_at"),
        "completed_at": interview.get("completed_at"),
        "final_evaluation": final_evaluation,
    })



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
    current_user: User = Depends(get_current_user),
):

    manager = get_session_manager(request)
    require_owned_interview(manager, session_id, current_user)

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
    current_user: User = Depends(get_current_user),
):

    manager = get_session_manager(request)
    require_owned_interview(manager, session_id, current_user)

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
    current_user: User = Depends(get_current_user),
):
    """Return the candidate-visible interview transcript."""

    manager = get_session_manager(request)

    require_owned_interview(manager, session_id, current_user)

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




@app.post("/api/site-visits")
def record_site_visit():
    with SessionLocal.begin() as db:
        total_visits = db.execute(
            text("""
                UPDATE site_visit_counter
                SET total_visits = total_visits + 1
                WHERE id = 1
                RETURNING total_visits
            """)
        ).scalar_one()

    return {"total_visits": total_visits}
