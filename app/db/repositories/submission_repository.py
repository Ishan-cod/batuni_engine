
from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Callable
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.db.database import SessionLocal
from app.db.models.interview import Interview
from app.db.models.submission import (
    Submission,
    SubmissionFailureCategory,
    SubmissionTestResult,
)
from app.interaction.submission_result_interpreter import (
    classify_test_result,
)


SessionFactory = Callable[[], Session]


# ============================================================
# CONVERSION HELPERS
# ============================================================

def _parse_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        result = value
    elif isinstance(value, str):
        result = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
    else:
        return datetime.now(timezone.utc)

    if result.tzinfo is None:
        result = result.replace(tzinfo=timezone.utc)

    return result


def _decimal_or_none(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None

    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None

    if not result.is_finite() or result < 0:
        return None

    return result


def _int_or_none(value: Any) -> int | None:
    if value is None or value == "":
        return None

    try:
        result = int(value)
    except (TypeError, ValueError):
        return None

    return result if result >= 0 else None


def _iso_datetime(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _metric_time(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


# ============================================================
# SUBMISSION REPOSITORY
# ============================================================

class SubmissionRepository:
    """
    Persists and reconstructs coding submissions for an interview.

    Responsibilities:
    1. Save interpreted submissions.
    2. Persist individual test results.
    3. Persist aggregated failure categories.
    4. Reconstruct submission history after a server restart.
    """

    def __init__(
        self,
        session_factory: SessionFactory = SessionLocal,
    ) -> None:
        self.session_factory = session_factory

    # ========================================================
    # SAVE SUBMISSION
    # ========================================================

    def save_submission(
        self,
        interview_id: UUID | str,
        submission: dict[str, Any],
        execution_analysis: dict[str, Any],
        candidate_visible_result: dict[str, Any],
    ) -> UUID:
        """
        Save one fully interpreted submission.

        Repeated calls using the same interview_id and submission_id
        update the existing record instead of creating duplicates.
        """

        interview_uuid = UUID(str(interview_id))

        # ----------------------------------------
        # Validate submission
        # ----------------------------------------

        submission_id = submission.get("submission_id")
        question_id = submission.get("question_id")
        language = submission.get("language")
        source_code = submission.get("source_code")

        if not submission_id:
            raise ValueError("submission_id is required")

        if not question_id:
            raise ValueError("question_id is required")

        if not language:
            raise ValueError("language is required")

        if not isinstance(source_code, str):
            raise ValueError("submission source_code is required")

        test_results = submission.get("test_results")

        if not isinstance(test_results, list) or not test_results:
            raise ValueError(
                "Submission must contain test results"
            )

        # ----------------------------------------
        # Classify test results
        # ----------------------------------------

        classified = [
            {
                "raw": result,
                "category": classify_test_result(result),
            }
            for result in test_results
        ]

        tests_total = len(classified)

        tests_passed = sum(
            item["category"] == "accepted"
            for item in classified
        )

        tests_failed = tests_total - tests_passed

        failure_counts = Counter(
            item["category"]
            for item in classified
            if item["category"] != "accepted"
        )

        # ----------------------------------------
        # Prepare submission metadata
        # ----------------------------------------

        outcome = (
            execution_analysis.get("outcome")
            or "unknown_failure"
        )

        created_at = _parse_datetime(
            submission.get("created_at")
        )

        analyzed_at = datetime.now(timezone.utc)

        execution_status = submission.get(
            "status",
            "completed",
        )

        if execution_status not in {
            "completed",
            "failed",
            "interrupted",
        }:
            execution_status = "completed"

        record_values = {
            "question_id": question_id,
            "language": language,
            "source_code": source_code,
            "execution_status": execution_status,
            "outcome": outcome,
            "tests_total": tests_total,
            "tests_passed": tests_passed,
            "tests_failed": tests_failed,
            "all_passed": tests_failed == 0,
            "candidate_feedback": candidate_visible_result.get(
                "feedback"
            ),
            "created_at": created_at,
            "analyzed_at": analyzed_at,
        }

        # ----------------------------------------
        # Database transaction
        # ----------------------------------------

        with self.session_factory() as db:
            try:
                # Verify that the interview exists.
                interview = db.get(
                    Interview,
                    interview_uuid,
                )

                if interview is None:
                    raise ValueError(
                        f"Interview not found: {interview_uuid}"
                    )

                # Look for an existing submission.
                record = db.scalar(
                    select(Submission).where(
                        Submission.interview_id == interview_uuid,
                        Submission.submission_id == submission_id,
                    )
                )

                if record is None:
                    # Create with ALL required fields before flush.
                    record = Submission(
                        interview_id=interview_uuid,
                        submission_id=submission_id,
                        **record_values,
                    )

                    db.add(record)

                else:
                    # Update existing submission.
                    for field, value in record_values.items():
                        setattr(record, field, value)

                    # Replace previous child records.
                    # This makes retrying idempotent.
                    db.execute(
                        delete(SubmissionTestResult).where(
                            SubmissionTestResult.submission_record_id
                            == record.id
                        )
                    )

                    db.execute(
                        delete(SubmissionFailureCategory).where(
                            SubmissionFailureCategory.submission_record_id
                            == record.id
                        )
                    )

                # Generate the database UUID before creating children.
                db.flush()

                # ----------------------------------------
                # Persist individual test results
                # ----------------------------------------

                test_rows = []

                for sequence, item in enumerate(
                    classified,
                    start=1,
                ):
                    raw = item["raw"]
                    category = item["category"]

                    visibility = raw.get(
                        "visibility",
                        "hidden",
                    )

                    # Anything not explicitly public is hidden.
                    if visibility != "public":
                        visibility = "hidden"

                    status_id = _int_or_none(
                        raw.get("status_id")
                    )

                    if visibility == "public":
                        test_case_id = str(
                            raw.get("test_case_id")
                            or f"public-{sequence}"
                        )

                        stdout = raw.get("stdout")
                        stderr = raw.get("stderr")
                        compile_output = raw.get("compile_output")
                        message = raw.get("message")

                    else:
                        # Never persist hidden test identifiers
                        # or hidden execution diagnostics.
                        test_case_id = None
                        stdout = None
                        stderr = None
                        compile_output = None
                        message = None

                    test_rows.append(
                        SubmissionTestResult(
                            submission_record_id=record.id,
                            test_sequence=sequence,
                            test_case_id=test_case_id,
                            visibility=visibility,
                            status=str(
                                raw.get("status") or "Unknown"
                            )[:120],
                            status_id=status_id,
                            category=category,
                            passed=(category == "accepted"),
                            execution_time_seconds=_decimal_or_none(
                                raw.get("time")
                            ),
                            memory_kb=_int_or_none(
                                raw.get("memory")
                            ),
                            stdout=stdout,
                            stderr=stderr,
                            compile_output=compile_output,
                            message=message,
                        )
                    )

                db.add_all(test_rows)

                # ----------------------------------------
                # Persist aggregated failure categories
                # ----------------------------------------

                failure_rows = [
                    SubmissionFailureCategory(
                        submission_record_id=record.id,
                        category=category,
                        failure_count=count,
                    )
                    for category, count in failure_counts.items()
                ]

                db.add_all(failure_rows)

                db.commit()

                return record.id

            except Exception:
                db.rollback()
                raise

    # ========================================================
    # GET SUBMISSION HISTORY
    # ========================================================

    def get_submission_history(
        self,
        interview_id: UUID | str,
    ) -> list[dict[str, Any]]:
        """
        Reconstruct submission_history in the format
        consumed by the final evaluator.
        """

        interview_uuid = UUID(str(interview_id))

        with self.session_factory() as db:
            records = db.scalars(
                select(Submission)
                .where(
                    Submission.interview_id == interview_uuid
                )
                .options(
                    selectinload(Submission.test_results),
                    selectinload(Submission.failure_categories),
                )
                .order_by(
                    Submission.created_at.asc(),
                    Submission.id.asc(),
                )
            ).all()

            history = []

            for record in records:

                public_results = [
                    result
                    for result in record.test_results
                    if result.visibility == "public"
                ]

                hidden_results = [
                    result
                    for result in record.test_results
                    if result.visibility == "hidden"
                ]

                public_passed = sum(
                    result.passed
                    for result in public_results
                )

                hidden_passed = sum(
                    result.passed
                    for result in hidden_results
                )

                public_diagnostics = [
                    {
                        "test_case_id": result.test_case_id,
                        "status": result.status,
                        "passed": result.passed,
                        "stdout": result.stdout,
                        "stderr": result.stderr,
                        "compile_output": result.compile_output,
                        "message": result.message,
                        "time": _metric_time(
                            result.execution_time_seconds
                        ),
                        "memory": result.memory_kb,
                    }
                    for result in public_results
                ]

                history.append(
                    {
                        "submission_id": record.submission_id,
                        "question_id": record.question_id,
                        "language": record.language,
                        "source_code": record.source_code,
                        "outcome": record.outcome,
                        "tests_total": record.tests_total,
                        "tests_passed": record.tests_passed,
                        "tests_failed": record.tests_failed,
                        "all_passed": record.all_passed,
                        "created_at": _iso_datetime(
                            record.created_at
                        ),
                        "failure_categories": [
                            {
                                "category": item.category,
                                "count": item.failure_count,
                            }
                            for item in record.failure_categories
                        ],
                        "public_tests": {
                            "total": len(public_results),
                            "passed": public_passed,
                            "failed": (
                                len(public_results) - public_passed
                            ),
                        },
                        "hidden_tests": {
                            "total": len(hidden_results),
                            "passed": hidden_passed,
                            "failed": (
                                len(hidden_results) - hidden_passed
                            ),
                        },
                        "public_diagnostics": public_diagnostics,
                    }
                )

            return history

    # ========================================================
    # GET LATEST SUBMISSION
    # ========================================================

    def get_latest_submission(
        self,
        interview_id: UUID | str,
    ) -> dict[str, Any] | None:
        """
        Reconstruct latest_submission, including test results.
        """

        interview_uuid = UUID(str(interview_id))

        with self.session_factory() as db:
            record = db.scalar(
                select(Submission)
                .where(
                    Submission.interview_id == interview_uuid
                )
                .options(
                    selectinload(Submission.test_results),
                )
                .order_by(
                    Submission.created_at.desc(),
                    Submission.id.desc(),
                )
                .limit(1)
            )

            if record is None:
                return None

            test_results = []

            for result in record.test_results:

                item = {
                    "visibility": result.visibility,
                    "status": result.status,
                    "status_id": result.status_id,
                    "passed": result.passed,
                    "time": _metric_time(
                        result.execution_time_seconds
                    ),
                    "memory": result.memory_kb,
                }

                if result.visibility == "public":
                    item.update(
                        {
                            "test_case_id": result.test_case_id,
                            "stdout": result.stdout,
                            "stderr": result.stderr,
                            "compile_output": result.compile_output,
                            "message": result.message,
                        }
                    )

                test_results.append(item)

            return {
                "submission_id": record.submission_id,
                "question_id": record.question_id,
                "language": record.language,
                "status": record.execution_status,
                "tests_total": record.tests_total,
                "tests_passed": record.tests_passed,
                "tests_failed": record.tests_failed,
                "all_passed": record.all_passed,
                "created_at": _iso_datetime(
                    record.created_at
                ),
                "test_results": test_results,
            }
