import threading
from datetime import datetime, timezone
from uuid import UUID, uuid4

from app.db.database import SessionLocal
from app.db.models.interview import Interview, InterviewQuestion

from langgraph.checkpoint.memory import InMemorySaver

from app.interview.graph import build_interview_graph
from app.interaction.graph import build_interaction_graph
from app.question_factory.graph import build_question_factory_graph
from app.interaction.text_segmenter import SentenceSegmenter
from app.db.repositories.submission_repository import (
    SubmissionRepository,
)
from app.db.repositories.interaction_repository import (
    InteractionRepository,
)
from app.db.repositories.preparation_repository import (
    PreparationFingerprint,
    PreparationRepository,
)

from app.db.repositories.interview_repository import InterviewRepository
from fastapi.encoders import jsonable_encoder
from app.practice.presets import (
    build_quick_practice_fingerprint,
    build_quick_practice_outputs,
)

class InterviewBusyError(RuntimeError):
    pass


class InterviewSessionManager:

    def __init__(
        self,
        repository,
        judge0_client,
        include_drafts: bool = False,
        max_questions: int = 3,
    ):
              
        if max_questions < 1:
            raise ValueError("max_questions must be at least 1")

        self.repository = repository
        self.include_drafts = include_drafts
        self.max_questions = max_questions


        # -----------------------------------
        # DATABASE REPOSITORIES
        # -----------------------------------

        self.preparation_result_repository = PreparationRepository(SessionLocal)
        self.interview_repository = InterviewRepository(SessionLocal)

        # -----------------------------------
        # PREPARATION GRAPH
        # -----------------------------------

        self.preparation_graph = build_interview_graph(
            repository=repository,
            include_drafts=include_drafts,
            checkpointer=None,
        )

        # -----------------------------------
        # QUESTION FACTORY
        # -----------------------------------

        self.question_factory_graph = build_question_factory_graph(
            repository=repository,
            include_drafts=include_drafts,
            checkpointer=None,
        )

        # -----------------------------------
        # INTERACTION GRAPH
        # -----------------------------------

        self.checkpointer = InMemorySaver()

        self.submission_repository = SubmissionRepository()
        self.interaction_repository = InteractionRepository()

        self.interaction_graph = build_interaction_graph(
            checkpointer=self.checkpointer,
            judge0_client=judge0_client,
            submission_repository=self.submission_repository,
        )

        self.sessions: dict[str, dict] = {}
        self._sessions_lock = threading.RLock()



    def _prepare_quick_practice(self, preparation_input: dict) -> dict:
        """Build or load deterministic preparation, then select its first question."""

        target_role = (preparation_input.get("target_role") or "").strip()
        interview_focus = preparation_input.get("interview_focus", "general")
        difficulty = preparation_input.get("difficulty", "medium")
        company_name = preparation_input.get("company_name")

        fingerprint_data = build_quick_practice_fingerprint(
            target_role=target_role,
            interview_focus=interview_focus,
            difficulty=difficulty,
            company_name=company_name,
        )

        fingerprint = PreparationFingerprint(**fingerprint_data)

        # Reuse a previously stored deterministic preparation profile.
        prepared = self.preparation_result_repository.get_completed(
            fingerprint.input_fingerprint
        )

        if prepared is None:
            outputs = build_quick_practice_outputs(
                target_role=target_role,
                interview_focus=interview_focus,
                difficulty=difficulty,
            )

            # Persist through the same repository used by personalized interviews.
            preparation_run_id = self.preparation_result_repository.save_completed(
                fingerprint,
                outputs,
            )

            prepared = {
                "preparation_run_id": str(preparation_run_id),
                **outputs,
            }

        # Use the existing Question Factory, not a second selection implementation.
        question_result = self.question_factory_graph.invoke(
            {
                "interview_plan": prepared["interview_plan"],
                "role_analysis": prepared["role_analysis"],
                "asked_question_ids": [],
            }
        )

        prepared.update(question_result)

        return prepared





    def _persist_new_interview(
        self,
        session_id: str,
        preparation_run_id: str,
        selected_question: dict,
        user_id: str,
    ) -> None:

        interview_id = UUID(session_id)
        preparation_id = UUID(str(preparation_run_id))
        owner_id = UUID(str(user_id))

        with SessionLocal() as db:
            interview = Interview(
                id=interview_id,
                preparation_run_id=preparation_id,
                user_id=owner_id,
                status="ready",
                current_question_number=1,
                max_questions=self.max_questions,
                interaction_started=False,
                awaiting_end_confirmation=False,
            )

            first_question = InterviewQuestion(
                id=uuid4(),
                interview_id=interview_id,
                question_id=selected_question["question_id"],
                question_version=selected_question["version"],
                question_number=1,
            )

            db.add(interview)
            db.add(first_question)
            db.commit()

    def _acquire_session_lock(self, session_id: str):
        session = self.sessions.get(session_id)

        if session is None:
            session = self._restore_session(session_id)

        lock = session["event_lock"]

        if not lock.acquire(blocking=False):
            raise InterviewBusyError(
                "Another event is currently being processed for this interview."
            )

        return session, lock
    
    
    
    def _claim_event(self, session: dict, event: dict):
        event_id = event.get("event_id")

        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("A valid event_id is required")

        processed = session["processed_events"]
        existing = processed.get(event_id)

        if existing is not None:
            if existing["payload"] != event:
                raise ValueError(
                    "This event_id was already used with different content."
                )

            return existing, False

        record = {
            "payload": dict(event),
            "status": "processing",
            "result": None,
            "stream_events": None,
            "error": None,
        }

        processed[event_id] = record
        session["event_order"].append(event_id)

        return record, True
    


    def _claim_durable_event(
        self,
        session_id: str,
        session: dict,
        event: dict,
    ):
        """
        Claim an event in both the local cache and PostgreSQL.

        PostgreSQL is authoritative for whether an event has
        already been processed.
        """

        record, local_is_new = self._claim_event(
            session,
            event,
        )

        try:
            durable = self.interaction_repository.claim_event(
                interview_id=session_id,
                event=event,
            )

        except Exception:
            # Remove the local claim if the database claim failed.
            if local_is_new:
                event_id = event["event_id"]

                session["processed_events"].pop(
                    event_id,
                    None,
                )

                if event_id in session["event_order"]:
                    session["event_order"].remove(event_id)

            raise

        record["event_record_id"] = str(
            durable["event_record_id"]
        )

        if not durable["is_new"]:
            # A database record already exists. Never execute it again.
            record["status"] = durable["status"]

            if local_is_new:
                record["result"] = None
                record["stream_events"] = None

            local_is_new = False

        elif not local_is_new:
            raise RuntimeError(
                "Event exists in the local cache but not in PostgreSQL"
            )

        return (
            record,
            local_is_new,
            str(durable["event_record_id"]),
        )

    def _persist_completed_event(
        self,
        session_id: str,
        event_record_id: str,
        result: dict,
    ) -> None:
        """
        Persist the final conversation history, then mark the
        event completed.

        The message transaction must succeed before the event
        is marked completed.
        """

        config = {
            "configurable": {
                "thread_id": session_id,
            }
        }

        snapshot = self.interaction_graph.get_state(config)
        graph_state = dict(snapshot.values)

        conversation_history = graph_state.get(
            "conversation_history",
            [],
        )

        self.interaction_repository.append_conversation_history(
            interview_id=session_id,
            conversation_history=conversation_history,
            event_record_id=event_record_id,
        )

        interaction_status = (
            graph_state.get("interaction_status")
            or result.get("interaction_status")
        )

        interview_completed = bool(graph_state.get("interview_completed"))

        final_evaluation = (
            graph_state.get("final_evaluation")
            or result.get("final_evaluation")
        )

        if interview_completed:
            if not isinstance(final_evaluation, dict):
                raise RuntimeError(
                    "Interview completed without a final evaluation report."
                )

            final_evaluation = jsonable_encoder(final_evaluation)





        progress_updates = {
            "status": "completed" if interview_completed else "active",
            "current_question_number": int(
                graph_state.get("current_question_index")
                or self.sessions[session_id]["current_question_index"]
            ),
            "interaction_started": True,
            "awaiting_end_confirmation": bool(
                graph_state.get("awaiting_end_confirmation", False)
            ),
            "end_reason": graph_state.get("end_reason"),
            "interaction_status": interaction_status,
            "current_code": graph_state.get("current_code") or "",
            "current_language": graph_state.get("language") or "",
            "hint_level": int(graph_state.get("hint_level", 0) or 0),
            "hints_used": int(graph_state.get("hints_used", 0) or 0),
            "final_evaluation_status": (
                graph_state.get("final_evaluation_status") or "not_started"
            ),
            "completed_at": datetime.now(timezone.utc) if interview_completed else None,
        }

        if interview_completed:
            progress_updates["final_evaluation"] = final_evaluation



        self.interview_repository.update_interview_progress(
            session_id,
            **progress_updates,
        )

        if interview_completed:
            session = self.sessions.get(session_id)
            if session is not None:
                session["completed"] = True

        self.interaction_repository.update_event_status(
            event_record_id=event_record_id,
            status="completed",
            interaction_status=interaction_status,
        )

    def _mark_event_failed(
        self,
        event_record_id: str,
        error: Exception,
        status: str = "failed",
    ) -> None:
        """Persist a failed or interrupted event."""

        self.interaction_repository.update_event_status(
            event_record_id=event_record_id,
            status=status,
            error_message=str(error)[:4000],
        )



    @staticmethod
    def _prune_event_cache(session: dict, limit: int = 128):

        processed = session["processed_events"]
        order = session["event_order"]

        while len(processed) > limit:

            removable_id = next(
                (
                    event_id
                    for event_id in order
                    if processed[event_id]["status"] != "processing"
                ),
                None,
            )

            if removable_id is None:
                break

            order.remove(removable_id)
            processed.pop(removable_id, None)
    # ---------------------------------------
    # QUESTION HISTORY HELPER
    # ---------------------------------------

    @staticmethod
    def question_record(question: dict, index: int) -> dict:

        return {
            "question_id": question["question_id"],
            "version": question["version"],
            "title": question["title"],
            "difficulty": question.get("difficulty"),
            "topics": question.get("topics", []),
            "statement": (
                question.get("statement")
                or (question.get("content") or {}).get("statement_markdown")
            ),
            "constraints": (
                question.get("constraints")
                or (question.get("content") or {}).get("constraints", [])
            ),
            "question_number": index,
        }

    @staticmethod
    def _make_public_question(question: dict) -> dict:
        """Build the candidate-facing question using an explicit safe-field allowlist."""
        content = question.get("content") or {}
        assessment = question.get("assessment") or {}

        statement = (
            content.get("statement_markdown")
            or content.get("statement")
            or question.get("statement")
        )
        constraints = (
            content.get("constraints")
            or question.get("constraints", [])
        )
        examples = (
            content.get("examples")
            or question.get("examples", [])
        )
        supported_languages = (
            assessment.get("supported_languages")
            or question.get("supported_languages", [])
        )
        execution_limits = (
            assessment.get("execution_limits")
            or question.get("execution_limits", {})
        )

        if not isinstance(statement, str) or not statement.strip():
            raise ValueError("Question has no candidate-facing statement")

        # Do not return the raw question document. In particular, never expose
        # hidden tests, reference solutions, editorial content, or evaluation rubrics.
        return {
            "question_id": question["question_id"],
            "version": question["version"],
            "title": question["title"],
            "difficulty": question.get("difficulty"),
            "topics": list(question.get("topics", [])),
            "statement": statement,
            "input_format": content.get("input_format") or question.get("input_format"),
            "output_format": content.get("output_format") or question.get("output_format"),
            "constraints": list(constraints or []),
            "examples": [
                {
                    key: example[key]
                    for key in ("input", "output", "explanation")
                    if key in example
                }
                for example in examples
                if isinstance(example, dict)
            ],
            "supported_languages": list(supported_languages or []),
            "execution_limits": dict(execution_limits or {}),
        }

    def _restore_session(self, session_id: str) -> dict:
        """Rebuild an in-memory session and LangGraph checkpoint from Neon."""
        existing = self.sessions.get(session_id)
        if existing is not None:
            return existing

        # Only one thread in this process should reconstruct a given session.
        with self._sessions_lock:
            existing = self.sessions.get(session_id)
            if existing is not None:
                return existing

            interview = self.interview_repository.get_interview_restore_data(
                session_id
            )
            if interview is None:
                raise ValueError("Interview session not found")

            status = interview["status"]
            if status == "failed":
                raise ValueError("This interview is marked as failed and cannot be resumed")
            if status not in {"ready", "active", "completed"}:
                raise ValueError(f"Interview status '{status}' cannot be restored")

            prepared = self.preparation_result_repository.get_completed_by_id(
                interview["preparation_run_id"]
            )
            if prepared is None:
                raise RuntimeError(
                    "The completed preparation result for this interview could not be found"
                )

            assigned_questions = sorted(
                interview.get("questions", []),
                key=lambda item: item["question_number"],
            )
            if not assigned_questions:
                raise RuntimeError("Interview has no persisted question assignments")

            question_history = []
            asked_question_ids = []
            selected_question = None
            current_question_number = interview["current_question_number"]

            for assignment in assigned_questions:
                question = self.repository.get_by_question_id(
                    assignment["question_id"],
                    assignment["question_version"],
                )
                if question is None:
                    raise RuntimeError(
                        "An assigned question version is missing from the question bank: "
                        f"{assignment['question_id']}@{assignment['question_version']}"
                    )

                asked_question_ids.append(question["question_id"])
                question_history.append(
                    self.question_record(question, assignment["question_number"])
                )

                if assignment["question_number"] == current_question_number:
                    selected_question = question

            if selected_question is None:
                raise RuntimeError(
                    "The current interview question is not present in the assigned-question history"
                )

            public_question = self._make_public_question(selected_question)
            conversation_history = (
                self.interaction_repository.get_conversation_history(session_id)
            )
            submission_history = self.submission_repository.get_submission_history(
                session_id
            )
            latest_submission = self.submission_repository.get_latest_submission(
                session_id
            ) or {}

            # The latest submission may belong to a previous question. Keep the
            # complete history for evaluation, but do not attach an old submission
            # as the active question's current submission.
            if latest_submission.get("question_id") != selected_question["question_id"]:
                latest_submission = {}

            initial_state = {
                "interview_id": session_id,
                "selected_question": selected_question,
                "public_question": public_question,
                "resume_analysis": prepared.get("resume_analysis"),
                "role_analysis": prepared.get("role_analysis"),
                "interview_plan": prepared.get("interview_plan"),
                "conversation_history": conversation_history,
                "submission_history": submission_history,
                "latest_submission": latest_submission,
                "asked_question_ids": asked_question_ids,
                "question_history": question_history,
                "current_question_index": current_question_number,
                "max_questions": interview["max_questions"],
                "current_code": interview.get("current_code") or "",
                "language": (
                    interview.get("current_language")
                    or latest_submission.get("language")
                    or ""
                ),
                "submission_id": latest_submission.get("submission_id", ""),
                "hint_level": interview.get("hint_level", 0),
                "hints_used": interview.get("hints_used", 0),
                "awaiting_end_confirmation": interview.get(
                    "awaiting_end_confirmation", False
                ),
                "interview_completed": status == "completed",
                "final_evaluation_status": (
                    interview.get("final_evaluation_status") or "not_started"
                ),
                "interaction_status": interview.get("interaction_status") or "",
            }

            interaction_started = bool(interview["interaction_started"])
            completed = status == "completed"

            # A finished interview is represented locally as completed, but we
            # don't need to create a resumable graph checkpoint for it.
            if interaction_started and not completed:
                config = {"configurable": {"thread_id": session_id}}
                self.interaction_graph.invoke(
                    {
                        **initial_state,
                        "_restore_checkpoint": True,
                    },
                    config=config,
                )

            session = {
                "initial_state": initial_state,
                "interaction_started": interaction_started,
                "completed": completed,
                "preparation_run_id": interview["preparation_run_id"],
                "asked_question_ids": asked_question_ids,
                "question_history": question_history,
                "current_question_index": current_question_number,
                "max_questions": interview["max_questions"],
                "event_lock": threading.Lock(),
                "processed_events": {},
                "event_order": [],
            }

            self.sessions[session_id] = session
            return session



    def get_workspace_restore_data(self, session_id: str) -> dict:
        """Return safe workspace state, rebuilding the session from PostgreSQL if needed."""
        session, lock = self._acquire_session_lock(session_id)
        try:
            if session["completed"]:
                raise ValueError("This interview is already completed")

            state = session["initial_state"]

            # After the first candidate event, the latest question and code live
            # in the LangGraph checkpoint. _restore_session recreates that
            # checkpoint from durable PostgreSQL records after a process restart.
            if session["interaction_started"]:
                config = {"configurable": {"thread_id": session_id}}
                snapshot = self.interaction_graph.get_state(config)
                if snapshot and snapshot.values:
                    state = dict(snapshot.values)

            public_question = (
                state.get("public_question")
                or session["initial_state"].get("public_question")
            )
            if not isinstance(public_question, dict):
                raise RuntimeError("The current public question could not be restored")

            return {
                "session_id": session_id,
                "public_question": public_question,
                "question_number": int(
                    state.get("current_question_index")
                    or session.get("current_question_index")
                    or 1
                ),
                "max_questions": int(
                    state.get("max_questions")
                    or session.get("max_questions")
                    or self.max_questions
                ),
                "interaction_status": (
                    state.get("interaction_status") or "interview_ready"
                ),
                "current_code": state.get("current_code") or "",
                "current_language": state.get("language") or "",
                "status": "active" if session["interaction_started"] else "ready",
            }
        finally:
            lock.release()
    # ---------------------------------------
    # START INTERVIEW
    # ---------------------------------------

    def start_interview(
        self,
        preparation_input: dict,
        user_id: str,
    ) -> dict:

        practice_mode = preparation_input.get(
    "practice_mode",
    "personalized",
)

        if not preparation_input.get("target_role"):
            raise ValueError("Target role is required")

        if practice_mode == "quick":

            # Deterministic preset; no preparation LLM calls.
            prepared = self._prepare_quick_practice(preparation_input)

        elif practice_mode == "personalized":

            if not preparation_input.get("resume_text"):
                raise ValueError(
                    "Resume text is required for a personalized interview"
                )

            # Keep the existing personalized preparation graph unchanged.
            prepared = self.preparation_graph.invoke(
                preparation_input
            )

        else:
            raise ValueError("Unsupported practice mode")
        
        selected_question = prepared.get("selected_question")
        public_question = prepared.get("public_question")

        if not selected_question or not public_question:
            raise ValueError("Question selection failed")

        preparation_run_id = prepared.get("preparation_run_id")

        if not preparation_run_id:
            raise RuntimeError(
                "Preparation graph did not return a preparation_run_id"
            )

        session_id = str(uuid4())

        first_question_id = selected_question["question_id"]

        asked_question_ids = [first_question_id]

        question_history = [
            self.question_record(selected_question, 1)
        ]

        # -----------------------------------
        # INITIAL INTERACTION STATE
        # -----------------------------------
        self._persist_new_interview(
            session_id=session_id,
            preparation_run_id=preparation_run_id,
            selected_question=selected_question,
            user_id=user_id,
        )

        initial_state = {
            "interview_id": session_id,
            "selected_question": selected_question,
            "public_question": public_question,

            "resume_analysis": prepared.get("resume_analysis"),
            "role_analysis": prepared.get("role_analysis"),
            "interview_plan": prepared.get("interview_plan"),

            "conversation_history": [],
            "submission_history": [],

            "asked_question_ids": asked_question_ids,
            "question_history": question_history,
            "current_question_index": 1,
            "max_questions": self.max_questions,

            "hint_level": 0,
            "hints_used": 0,

            "awaiting_end_confirmation": False,
            "interview_completed": False,
            "final_evaluation_status": "not_started",
        }

        self.sessions[session_id] = {
            "initial_state": initial_state,
            "interaction_started": False,
            "completed": False,

            "preparation_run_id": str(preparation_run_id),

            "asked_question_ids": asked_question_ids,
            "question_history": question_history,
            "current_question_index": 1,
            "max_questions": self.max_questions,
            "event_lock": threading.Lock(),
            "processed_events": {},
            "event_order": [],
        }

        return {
            "session_id": session_id,
            "public_question": public_question,
            "question_number": 1,
            "max_questions": self.max_questions,
            "interaction_status": "interview_ready",
            "preparation_run_id": str(preparation_run_id),
        }

    # ---------------------------------------
    # PROCESS INTERVIEW EVENT
    # ---------------------------------------

    
    def _prepare_event(self, session_id: str, event: dict):

        session = self.sessions.get(session_id)

        if session is None:
            session = self._restore_session(session_id)

        if session["completed"]:
            raise ValueError("Interview is already completed")

        event_type = event.get("event_type")

        allowed_fields = {
            "candidate_message": {
                "event_id",
                "candidate_message",
            },
            "code_submitted": {
                "event_id",
                "current_code",
                "language",
                "submission_id",
            },
            "finish_interview": {
                "event_id",
            },
            "time_expired": {
                "event_id",
            },
        }

        if event_type not in allowed_fields:
            raise ValueError(f"Invalid interview event: {event_type}")

        unexpected_fields = (
            set(event.keys())
            - {"event_type"}
            - allowed_fields[event_type]
        )

        if unexpected_fields:
            raise ValueError(
                f"Unexpected event fields: {unexpected_fields}"
            )

        event_payload = {
            "event_type": event_type,
            # Clear the previous turn's response.
            "assistant_response": "",
            **{
                key: value
                for key, value in event.items()
                if key in allowed_fields[event_type]
            },
        }

        config = {
            "configurable": {
                "thread_id": session_id
            }
        }

        if not session["interaction_started"]:
            graph_input = {
                **session["initial_state"],
                **event_payload,
            }
        else:
            graph_input = event_payload

        return session, event_type, config, graph_input

    def validate_event(self, session_id: str, event: dict):
        """Validate before starting the HTTP streaming response."""
        self._prepare_event(session_id, event)

    
    def process_event(
        self,
        session_id: str,
        event: dict,
    ) -> dict:

        session, lock = self._acquire_session_lock(session_id)

        try:
            _, _, config, graph_input = self._prepare_event(
                session_id,
                event,
            )

            record, is_new, event_record_id = (
                self._claim_durable_event(
                    session_id=session_id,
                    session=session,
                    event=event,
                )
            )

            # -----------------------------------
            # HANDLE DUPLICATE EVENTS
            # -----------------------------------

            if not is_new:

                if (
                    record["status"] == "completed"
                    and record.get("result") is not None
                ):
                    return record["result"]

                if record["status"] == "completed":
                    raise ValueError(
                        "This event was already completed, but its "
                        "previous response is unavailable for replay. "
                        "It will not be executed again."
                    )

                raise ValueError(
                    "This event was already attempted and did not "
                    "complete. It will not be executed again with "
                    "the same event_id."
                )

            # -----------------------------------
            # EXECUTE GRAPH
            # -----------------------------------

            try:
                result = self.interaction_graph.invoke(
                    graph_input,
                    config=config,
                )

                session["interaction_started"] = True

                if (
                    result.get("interaction_status")
                    == "next_question_requested"
                ):
                    result = self.advance_to_next_question(
                        session_id
                    )

                if result.get("interview_completed"):
                    session["completed"] = True

                # Persist transcript before marking the event completed.
                self._persist_completed_event(
                    session_id=session_id,
                    event_record_id=event_record_id,
                    result=result,
                )

                record["result"] = result
                record["status"] = "completed"

                self._prune_event_cache(session)

                return result

            except Exception as exc:

                if record["status"] != "completed":

                    record["status"] = "failed"
                    record["error"] = str(exc)[:4000]

                    self._mark_event_failed(
                        event_record_id=event_record_id,
                        error=exc,
                        status="failed",
                    )

                    self._prune_event_cache(session)

                raise

        finally:
            lock.release()


    @staticmethod
    def _extract_text(content) -> str:

        if isinstance(content, str):
            return content

        if isinstance(content, list):
            parts = []

            for block in content:
                if isinstance(block, str):
                    parts.append(block)

                elif (
                    isinstance(block, dict)
                    and block.get("type") in {"text", "output_text"}
                ):
                    text = block.get("text")
                    if isinstance(text, str):
                        parts.append(text)

            return "".join(parts)

        return ""


    def stream_event(self, session_id: str, event: dict):

        try:
            session, lock = self._acquire_session_lock(session_id)

        except InterviewBusyError as exc:
            yield {
                "type": "error",
                "message": str(exc),
            }
            return

        except ValueError as exc:
            yield {
                "type": "error",
                "message": str(exc),
            }
            return

        try:
            # Validate before claiming the event.
            self._prepare_event(session_id, event)

            record, is_new, event_record_id = (
                self._claim_durable_event(
                    session_id=session_id,
                    session=session,
                    event=event,
                )
            )

            # Reuse completed stream instead of executing graph again.
            if not is_new:

                if record["status"] == "completed":

                    if record["stream_events"] is not None:
                        yield from record["stream_events"]

                    elif record.get("result") is None:
                        yield {
                            "type": "error",
                            "message": (
                                "This event was already completed, but its previous "
                                "response is unavailable for replay. It will not "
                                "be executed again."
                            ),
                        }
                        return

                    else:
                        # The same event was previously processed using
                        # the non-streaming endpoint.
                        result = record["result"]
                        turn_id = str(uuid4())
                        response = result.get("assistant_response")

                        yield {
                            "type": "status",
                            "turn_id": turn_id,
                            "stage": "replayed",
                            "message": "Reusing the previous result.",
                        }

                        if isinstance(response, str) and response.strip():

                            message_id = str(uuid4())

                            yield {
                                "type": "message_start",
                                "turn_id": turn_id,
                                "message_id": message_id,
                                "role": "assistant",
                            }

                            yield {
                                "type": "token",
                                "turn_id": turn_id,
                                "message_id": message_id,
                                "sequence": 1,
                                "text": response,
                            }

                            segmenter = SentenceSegmenter()

                            for index, sentence in enumerate(
                                segmenter.feed(response, final=True),
                                start=1,
                            ):
                                yield {
                                    "type": "speech_segment",
                                    "turn_id": turn_id,
                                    "message_id": message_id,
                                    "sequence": index,
                                    "text": sentence,
                                }

                            yield {
                                "type": "message_end",
                                "turn_id": turn_id,
                                "message_id": message_id,
                            }

                        yield {
                            "type": "complete",
                            "turn_id": turn_id,
                            "result": result,
                        }

                    return

                yield {
                    "type": "error",
                    "message": (
                        "This event was already attempted and did not "
                        "complete. Please check the interview state."
                    ),
                }
                return

            emitted_events = []

            stream = self._stream_event_impl(session_id, event)

            try:
                for item in stream:

                    emitted_events.append(item)

                    if item["type"] == "complete":

                        record["result"] = item["result"]

                        self._persist_completed_event(
                            session_id=session_id,
                            event_record_id=event_record_id,
                            result=item["result"],
                        )

                        record["status"] = "completed"

                    yield item

                # A stream must have reached its durable completion step.
                if record["status"] != "completed":
                    raise RuntimeError(
                        "Streaming ended without persisting event completion"
                    )

                # Cache the stream for same-process replay.
                record["stream_events"] = emitted_events

                self._prune_event_cache(session)

            except GeneratorExit:
                # Do not downgrade an event whose graph and transcript
                # were already durably completed.
                if record["status"] != "completed":

                    record["status"] = "interrupted"
                    record["error"] = (
                        "The client disconnected during streaming."
                    )

                    self._mark_event_failed(
                        event_record_id=event_record_id,
                        error=RuntimeError(
                            "The client disconnected during streaming."
                        ),
                        status="interrupted",
                    )

                    self._prune_event_cache(session)

                raise

            except Exception:

                record["status"] = "failed"
                record["error"] = "Streaming event processing failed."

                self._prune_event_cache(session)
                raise

            finally:
                stream.close()

        except GeneratorExit:
            raise

        finally:
            lock.release()




    def _stream_event_impl(self, session_id: str, event: dict):

        session, event_type, config, graph_input = self._prepare_event(
            session_id,
            event,
        )

        turn_id = str(uuid4())

        yield {
            "type": "status",
            "turn_id": turn_id,
            "stage": "accepted",
            "message": "Request received. Processing...",
        }

        # Only these nodes generate text intended for the candidate.
        # Do not stream intent classification or final evaluator output.
        visible_nodes = {
            "hint_agent",
            "clarification_agent",
            "discussion_agent",
            "interview_response_agent",
            "submission_feedback_agent",
        }

        node_statuses = {
            "event_router": (
                "routing",
                "Processing your request...",
            ),
            "submission_persistence": (
                "persisting",
                "Saving your submission...",
            ),
            "intent_classifier": (
                "understanding",
                "Understanding your message...",
            ),
            "hint_agent": (
                "responding",
                "Preparing a hint...",
            ),
            "clarification_agent": (
                "responding",
                "Preparing a clarification...",
            ),
            "discussion_agent": (
                "responding",
                "Thinking through your question...",
            ),
            "interview_response_agent": (
                "responding",
                "Preparing a response...",
            ),
            "judge0_runner": (
                "executing",
                "Running your code...",
            ),
            "submission_result_interpreter": (
                "checking",
                "Checking the test results...",
            ),
            "submission_feedback_agent": (
                "feedback",
                "Preparing submission feedback...",
            ),
            "final_evaluator": (
                "evaluating",
                "Evaluating your interview...",
            ),
            "continuation_controller": (
                "continuing",
                "Processing your request...",
            ),
            "end_confirmation_request": (
                "confirmation",
                "Preparing confirmation...",
            ),
            "end_confirmation_handler": (
                "confirmation",
                "Processing your confirmation...",
            ),
        }

        active_message_id = None
        active_node = None

        sequence = 0
        speech_sequence = 0

        speech_segmenter = None

        streamed_text = False

        # LangGraph v2 produces typed stream events.
        # Task events provide node-start progress.
        # Message events provide LLM token chunks.
        for part in self.interaction_graph.stream(
            graph_input,
            config=config,
            stream_mode=["messages", "tasks"],
            version="v2",
            durability="sync",
        ):

            part_type = part.get("type")

            # -----------------------------------
            # NODE PROGRESS
            # -----------------------------------

            if part_type == "tasks":

                task = part.get("data", {})

                # Task start events have an input field.
                # Never forward that input: it contains graph state.
                if "input" not in task:
                    continue

                node_name = task.get("name")
                status_info = node_statuses.get(node_name)

                if status_info:
                    stage, message = status_info

                    yield {
                        "type": "status",
                        "turn_id": turn_id,
                        "stage": stage,
                        "message": message,
                    }

            # -----------------------------------
            # LLM TOKEN STREAM
            # -----------------------------------

            elif part_type == "messages":

                message_chunk, metadata = part.get("data", (None, {}))

                node_name = metadata.get("langgraph_node")

                # Never expose internal model calls.
                if node_name not in visible_nodes:
                    continue

                content = getattr(message_chunk, "content", None)
                text = self._extract_text(content)

                if not text:
                    continue

                # A new visible agent response starts here.
                if active_message_id is None or active_node != node_name:

                    # Flush the previous message's remaining speech text.
                    if active_message_id is not None:

                        for sentence in speech_segmenter.feed("", final=True):
                            speech_sequence += 1

                            yield {
                                "type": "speech_segment",
                                "turn_id": turn_id,
                                "message_id": active_message_id,
                                "sequence": speech_sequence,
                                "text": sentence,
                            }

                        yield {
                            "type": "message_end",
                            "turn_id": turn_id,
                            "message_id": active_message_id,
                        }

                    active_message_id = str(uuid4())
                    active_node = node_name

                    sequence = 0
                    speech_sequence = 0

                    speech_segmenter = SentenceSegmenter()

                    yield {
                        "type": "message_start",
                        "turn_id": turn_id,
                        "message_id": active_message_id,
                        "role": "assistant",
                    }
                # Emit the incoming text token immediately.
                sequence += 1
                streamed_text = True

                yield {
                    "type": "token",
                    "turn_id": turn_id,
                    "message_id": active_message_id,
                    "sequence": sequence,
                    "text": text,
                }

                # Feed the same token into the speech segmenter.
                for sentence in speech_segmenter.feed(text):

                    speech_sequence += 1

                    yield {
                        "type": "speech_segment",
                        "turn_id": turn_id,
                        "message_id": active_message_id,
                        "sequence": speech_sequence,
                        "text": sentence,
                    }

        # Close the last streamed assistant message.
        if active_message_id is not None:

            # Flush any remaining text, even without terminal punctuation.
            for sentence in speech_segmenter.feed("", final=True):

                speech_sequence += 1

                yield {
                    "type": "speech_segment",
                    "turn_id": turn_id,
                    "message_id": active_message_id,
                    "sequence": speech_sequence,
                    "text": sentence,
                }

            yield {
                "type": "message_end",
                "turn_id": turn_id,
                "message_id": active_message_id,
            }

        # The graph has finished. Read its persisted state.
        session["interaction_started"] = True

        snapshot = self.interaction_graph.get_state(config)
        result = dict(snapshot.values)

        # Preserve the existing next-question behaviour.
        if result.get("interaction_status") == "next_question_requested":

            yield {
                "type": "status",
                "turn_id": turn_id,
                "stage": "selecting_question",
                "message": "Selecting your next question...",
            }

            result = self.advance_to_next_question(session_id)

        if result.get("interview_completed"):
            session["completed"] = True

        # Deterministic nodes may return text without calling an LLM.
        # Send those responses through the same message protocol.
        static_response_allowed = (
            event_type in {"candidate_message", "code_submitted"}
            or result.get("interaction_status") in {
                "next_question_ready",
                "question_limit_reached",
                "no_more_questions",
            }
        )

        assistant_response = result.get("assistant_response")

        if (
            not streamed_text
            and static_response_allowed
            and isinstance(assistant_response, str)
            and assistant_response.strip()
        ):

            message_id = str(uuid4())

            yield {
                "type": "message_start",
                "turn_id": turn_id,
                "message_id": message_id,
                "role": "assistant",
            }

            yield {
                "type": "token",
                "turn_id": turn_id,
                "message_id": message_id,
                "sequence": 1,
                "text": assistant_response,
            }


            segmenter = SentenceSegmenter()

            for index, sentence in enumerate(
                segmenter.feed(assistant_response, final=True),
                start=1,
            ):
                yield {
                    "type": "speech_segment",
                    "turn_id": turn_id,
                    "message_id": message_id,
                    "sequence": index,
                    "text": sentence,
                }

            yield {
                "type": "message_end",
                "turn_id": turn_id,
                "message_id": message_id,
            }

        # Final state is passed to the API serializer.
        # It must never be sent directly to the browser.
        yield {
            "type": "complete",
            "turn_id": turn_id,
            "result": result,
        }


    def _record_continuation_response(
        self,
        config: dict,
        current_state: dict,
        status: str,
        message: str,
    ) -> dict:

        history = list(
            current_state.get("conversation_history", [])
        )

        history.append({
            "role": "assistant",
            "type": "continuation_controller",
            "content": message,
        })

        self.interaction_graph.update_state(
            config,
            {
                "assistant_response": message,
                "conversation_history": history,
                "interaction_status": status,
            }
        )

        return {
            "interaction_status": status,
            "assistant_response": message,
        }

    # ---------------------------------------
    # ADVANCE TO NEXT QUESTION
    # ---------------------------------------

    def advance_to_next_question(
        self,
        session_id: str,
    ) -> dict:

        session = self.sessions.get(session_id)

        if session is None:
            raise ValueError("Interview session not found")

        if session["completed"]:
            raise ValueError("Interview is already completed")

        if not session["interaction_started"]:
            raise ValueError(
                "Interview interaction has not started"
            )

        config = {
            "configurable": {
                "thread_id": session_id
            }
        }

        current_state = self.interaction_graph.get_state(config).values

        current_index = session["current_question_index"]
        max_questions = session["max_questions"]

        if current_state.get("awaiting_end_confirmation"):
            raise ValueError(
                "Resolve pending end-interview confirmation first"
            )

        if current_index >= max_questions:

            return self._record_continuation_response(
                config,
                current_state,
                "question_limit_reached",
                (
                    f"We've completed the planned {max_questions} questions. "
                    "Would you like to finish the interview?"
                )
            )

        if current_state.get("awaiting_end_confirmation"):
            raise ValueError(
                "Resolve pending end-interview confirmation first"
            )

        # -----------------------------------
        # RUN QUESTION FACTORY
        # -----------------------------------

        factory_input = {
            "interview_plan": session["initial_state"]["interview_plan"],
            "role_analysis": session["initial_state"]["role_analysis"],
            "asked_question_ids": list(
                session["asked_question_ids"]
            ),
        }

        try:

            next_question_result = self.question_factory_graph.invoke(
                factory_input
            )

        except ValueError as exc:

            if str(exc) == "No retrieved questions available for selection":

                return self._record_continuation_response(
                    config,
                    current_state,
                    "no_more_questions",
                    (
                        "There are no more matching coding questions available. "
                        "Would you like to finish the interview?"
                    )
                )

            raise

        next_question = next_question_result.get(
            "selected_question"
        )

        public_question = next_question_result.get(
            "public_question"
        )

        if not next_question or not public_question:
            raise ValueError(
                "Question Factory did not return a published question"
            )

        question_id = next_question["question_id"]

        if question_id in session["asked_question_ids"]:
            raise RuntimeError(
                "Question Factory selected a previously asked question"
            )

        # -----------------------------------
        # UPDATE SESSION METADATA
        # -----------------------------------

        next_index = current_index + 1

        updated_asked_ids = [
            *session["asked_question_ids"],
            question_id,
        ]

        updated_question_history = [
            *session["question_history"],
            self.question_record(next_question, next_index),
        ]

        assistant_response = (
            f"Let's move on to question {next_index}: "
            f"{public_question['title']}."
        )

        updated_conversation_history = list(
            current_state.get("conversation_history", [])
        )

        updated_conversation_history.append({
            "role": "assistant",
            "type": "continuation_controller",
            "content": assistant_response,
        })

        # -----------------------------------
        # UPDATE INTERACTION CHECKPOINT
        # -----------------------------------

        updates = {
            "selected_question": next_question,
            "public_question": public_question,

            "asked_question_ids": updated_asked_ids,
            "question_history": updated_question_history,
            "current_question_index": next_index,

            # Reset question-specific state.
            "current_code": "",
            "language": "",
            "submission_id": "",
            "latest_submission": {},

            "execution_analysis": {},
            "candidate_visible_result": {},

            "hint_level": 0,
            "hints_used": 0,

            "last_intent": "",
            "pending_intent": "",
            "pending_handler": "",
            "awaiting_end_confirmation": False,

            "assistant_response": "",
            "interaction_status": "question_ready",

            "retrieved_questions": next_question_result.get(
                "retrieved_questions", []
            ),
            "retrieval_metadata": next_question_result.get(
                "retrieval_metadata", {}
            ),
            "selection_metadata": next_question_result.get(
                "selection_metadata", {}
            ),
            "conversation_history": updated_conversation_history,
            "assistant_response": assistant_response,
        }

        # Persist the assignment first so Neon remains the source of truth
        # if the process stops between the DB commit and checkpoint update.
        self.interview_repository.assign_question(
            interview_id=session_id,
            question_id=next_question["question_id"],
            question_version=next_question["version"],
            question_number=next_index,
            complete_previous=True,
        )
        self.interview_repository.update_interview_progress(
            session_id,
            status="active",
            interaction_started=True,
            awaiting_end_confirmation=False,
            interaction_status="question_ready",
            current_code="",
            current_language="",
            hint_level=0,
            hints_used=0,
            final_evaluation_status=(
                current_state.get("final_evaluation_status") or "not_started"
            ),
        )

        # This updates the existing thread.
        # Conversation and submission histories are preserved.
        self.interaction_graph.update_state(
            config,
            updates,
        )

        # Update session registry only after checkpoint succeeds.
        session["asked_question_ids"] = updated_asked_ids
        session["question_history"] = updated_question_history
        session["current_question_index"] = next_index

        session["initial_state"]["selected_question"] = next_question
        session["initial_state"]["public_question"] = public_question

        return {
            "session_id": session_id,
            "public_question": public_question,
            "question_number": next_index,
            "max_questions": max_questions,
            "interaction_status": "next_question_ready",
            "assistant_response": assistant_response,
        }