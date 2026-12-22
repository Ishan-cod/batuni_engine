"""Shared Judge0-backed publication validation."""

from __future__ import annotations

from typing import Any

from app.interaction.judge0_client import Judge0Client
from app.question_bank.admin_schemas import AdminCreateQuestionRequest


class QuestionValidationError(ValueError):
    """Raised when a question is not safe to publish."""


def _normalized_question(
    document: dict[str, Any],
) -> dict[str, Any]:

    if isinstance(document.get("question"), dict):
        wrapper = document
    else:
        wrapper = {
            "status": "draft",
            "question": document,
        }

    request = AdminCreateQuestionRequest.model_validate(wrapper)

    return request.question.model_dump(exclude_none=True)


def validate_question_for_publication(
    question: dict[str, Any],
) -> dict[str, Any]:
    """Validate schema and all available public examples."""

    normalized = _normalized_question({
        "status": "draft",
        "question": question,
    })

    examples = normalized.get("examples") or []

    if not examples:
        raise QuestionValidationError(
            "At least one public example is required."
        )

    for index, example in enumerate(examples, start=1):
        if not example.get("input", "").strip():
            raise QuestionValidationError(
                f"Public example {index} has empty input."
            )

        if not example.get("output", "").strip():
            raise QuestionValidationError(
                f"Public example {index} has empty output."
            )

    return {
        "question_id": normalized["question_id"],
        "public_examples": len(examples),
        "hidden_testcases": len(
            normalized.get("hidden_test_cases") or []
        ),
        "status": "schema_validated",
        "validation_scope": "public_examples_only",
    }


def generate_expected_outputs(
    question: dict[str, Any],
    client: Judge0Client,
) -> tuple[dict[str, Any], int]:
    """Generate expected outputs from explicitly supplied test inputs."""

    updated = dict(question)

    reference = updated.get("reference_solution") or {}

    language = reference.get("language")
    source_code = reference.get("source_code")

    if not language or not source_code:
        raise QuestionValidationError(
            "Add reference_solution.language and "
            "reference_solution.source_code first."
        )

    candidates = updated.get("test_input_candidates")

    if not isinstance(candidates, list) or not candidates:
        raise QuestionValidationError(
            "Add test_input_candidates as an array of complete stdin strings."
        )

    existing = list(updated.get("hidden_test_cases") or [])

    seen_inputs = {
        str(item.get("input", ""))
        for item in [
            *updated.get("examples", []),
            *existing,
        ]
        if isinstance(item, dict)
    }

    next_index = len(existing) + 1

    for candidate in candidates:

        if not isinstance(candidate, str) or not candidate.strip():
            raise QuestionValidationError(
                "Every candidate testcase must be a non-empty input string."
            )

        if candidate in seen_inputs:
            raise QuestionValidationError(
                "A proposed hidden testcase duplicates an existing input."
            )

        result = client.run_program(
            source_code=source_code,
            language=language,
            stdin=candidate,
            execution_limits=updated.get("execution_limits", {}),
        )

        if result.get("status_id") != 3:
            details = (
                result.get("compile_output")
                or result.get("stderr")
                or result.get("message")
                or result.get("status")
            )

            raise QuestionValidationError(
                f"Reference solution failed on testcase "
                f"{next_index}: {details}"
            )

        output = result.get("stdout")

        if not isinstance(output, str) or not output.strip():
            raise QuestionValidationError(
                f"Reference solution produced empty output "
                f"for testcase {next_index}."
            )

        existing.append({
            "test_case_id": f"hidden-{next_index:03d}",
            "input": candidate,
            "expected_output": output,
        })

        seen_inputs.add(candidate)
        next_index += 1

    updated["hidden_test_cases"] = existing

    # These are authoring inputs, not permanent question metadata.
    updated.pop("test_input_candidates", None)

    return updated, len(candidates)


def validate_question_data(
    question: dict[str, Any],
    client: Judge0Client,
    *,
    minimum_hidden_tests: int = 5,
) -> dict[str, Any]:

    if minimum_hidden_tests < 1:
        raise QuestionValidationError(
            "minimum_hidden_tests must be at least 1."
        )

    normalized = _normalized_question({
        "status": "draft",
        "question": question,
    })

    reference = normalized.get("reference_solution")

    if not reference:
        raise QuestionValidationError(
            "Missing reference_solution."
        )

    language = reference["language"]
    source_code = reference["source_code"]

    if language not in normalized["supported_languages"]:
        raise QuestionValidationError(
            f"Reference language {language!r} "
            "is not in supported_languages."
        )

    approach = normalized.get("expected_approach")

    if not isinstance(approach, str) or len(approach.strip()) < 20:
        raise QuestionValidationError(
            "Add a meaningful expected_approach "
            "of at least 20 characters."
        )

    complexity = normalized.get("expected_complexity") or {}

    if not complexity.get("time") or not complexity.get("space"):
        raise QuestionValidationError(
            "Add expected_complexity with both time and space values."
        )

    hidden = normalized.get("hidden_test_cases", [])

    if len(hidden) < minimum_hidden_tests:
        raise QuestionValidationError(
            f"Need at least {minimum_hidden_tests} hidden testcases; "
            f"found {len(hidden)}."
        )

    testcases = []

    for index, example in enumerate(
        normalized["examples"],
        start=1,
    ):
        testcases.append({
            "test_case_id": f"public-{index}",
            "input": example["input"],
            "expected_output": example["output"],
        })

    for index, testcase in enumerate(hidden, start=1):
        testcases.append({
            "test_case_id": (
                testcase.get("test_case_id")
                or f"hidden-{index}"
            ),
            "input": testcase["input"],
            "expected_output": testcase["expected_output"],
        })

    hidden_inputs = [
        item["input"]
        for item in testcases[len(normalized["examples"]):]
    ]

    if len(set(hidden_inputs)) != len(hidden_inputs):
        raise QuestionValidationError(
            "Hidden testcase inputs must be unique."
        )

    testcase_ids = [
        item["test_case_id"]
        for item in testcases
    ]

    if len(set(testcase_ids)) != len(testcase_ids):
        raise QuestionValidationError(
            "Testcase IDs must be unique within a question."
        )

    results = client.execute_testcases(
        source_code=source_code,
        language=language,
        testcases=testcases,
        execution_limits=normalized["execution_limits"],
    )

    if len(results) != len(testcases):
        raise QuestionValidationError(
            f"Judge0 returned {len(results)} results "
            f"for {len(testcases)} testcases."
        )

    failures = []

    for testcase, result in zip(testcases, results):

        if not result.get("passed"):
            failures.append({
                "test_case_id": testcase["test_case_id"],
                "status": result.get("status"),
                "compile_output": result.get("compile_output"),
                "stderr": result.get("stderr"),
                "message": result.get("message"),
            })

    if failures:
        raise QuestionValidationError(
            f"Reference solution failed "
            f"{len(failures)}/{len(testcases)} cases. "
            f"First failure: {failures[0]}"
        )

    return {
        "question_id": normalized["question_id"],
        "testcases_passed": len(testcases),
        "public_testcases": len(normalized["examples"]),
        "hidden_testcases": len(hidden),
        "reference_language": language,
        "status": "passed",
    }