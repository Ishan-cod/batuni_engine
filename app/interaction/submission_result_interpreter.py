from collections import Counter
from typing import Any


# Judge0 standard status IDs, with descriptions used as fallback.
STATUS_ID_MAP = {
    1: "execution_pending",
    2: "execution_pending",
    3: "accepted",
    4: "wrong_answer",
    5: "time_limit_exceeded",
    6: "compilation_error",
    7: "runtime_error",
    8: "runtime_error",
    9: "runtime_error",
    10: "runtime_error",
    11: "runtime_error",
    12: "runtime_error",
    13: "execution_error",
    14: "runtime_error",
}


def classify_test_result(result: dict[str, Any]) -> str:

    if result.get("passed") is True:
        return "accepted"

    status = str(result.get("status", "")).lower().strip()

    try:
        status_id = int(result.get("status_id"))
    except (TypeError, ValueError):
        status_id = None

    # Prefer explicit status descriptions.
    if "compilation error" in status:
        return "compilation_error"

    if "time limit" in status:
        return "time_limit_exceeded"

    if "memory limit" in status:
        return "memory_limit_exceeded"

    if "wrong answer" in status:
        return "wrong_answer"

    if "internal error" in status:
        return "execution_error"

    if "runtime error" in status or "exec format" in status:
        return "runtime_error"

    # Fallback to Judge0 status IDs.
    if status_id in STATUS_ID_MAP:
        return STATUS_ID_MAP[status_id]

    return "unknown_failure"


def generate_feedback(
    outcome: str,
    tests_passed: int,
    tests_total: int,
) -> str:

    feedback = {
        "accepted": (
            "All test cases passed. Please explain your approach, "
            "correctness, and time and space complexity."
        ),

        "wrong_answer": (
            "Some test cases produced incorrect output. "
            "Review your implementation and consider edge cases."
        ),

        "compilation_error": (
            "Your code could not be compiled. "
            "Review the compiler diagnostics and correct the errors."
        ),

        "time_limit_exceeded": (
            "At least one test case exceeded the execution time limit. "
            "Consider improving your algorithmic complexity."
        ),

        "memory_limit_exceeded": (
            "Your solution exceeded the available memory limit. "
            "Review your memory usage and data structures."
        ),

        "runtime_error": (
            "Your program encountered a runtime error. "
            "Review input handling, array bounds, and invalid operations."
        ),

        "execution_error": (
            "The execution environment encountered an internal error. "
            "The correctness of this submission cannot be determined "
            "reliably from this execution."
        ),

        "execution_pending": (
            "Execution has not finished yet. The submission needs "
            "to be evaluated again after processing completes."
        ),

        "unknown_failure": (
            "Some test cases could not be passed. "
            "Review your implementation and try again."
        ),

        "mixed_failure": (
            "Your submission encountered multiple types of failures. "
            "Review the execution feedback and investigate each issue."
        ),
    }

    return feedback.get(
        outcome,
        f"Passed {tests_passed} out of {tests_total} test cases."
    )


def submission_result_interpreter_node(
    state: dict[str, Any]
) -> dict[str, Any]:

    submission = state.get("latest_submission")

    if not submission:
        raise ValueError("Latest submission is missing")

    test_results = submission.get("test_results", [])

    if not test_results:
        raise ValueError("Submission contains no test results")

    # -----------------------------------
    # CLASSIFY ALL TEST RESULTS
    # -----------------------------------

    classified_results = []

    for result in test_results:

        category = classify_test_result(result)

        classified_results.append({
            "visibility": result.get("visibility", "hidden"),
            "category": category,
            "passed": category == "accepted",
            "original": result,
        })

    passed_count = sum(
        result["passed"]
        for result in classified_results
    )

    total_count = len(classified_results)

    failed_results = [
        result
        for result in classified_results
        if not result["passed"]
    ]

    # -----------------------------------
    # DETERMINE OVERALL OUTCOME
    # -----------------------------------

    categories = [
        result["category"]
        for result in failed_results
    ]

    if not failed_results:
        outcome = "accepted"

    elif "execution_error" in categories:
        outcome = "execution_error"

    elif "execution_pending" in categories:
        outcome = "execution_pending"

    elif len(set(categories)) == 1:
        outcome = categories[0]

    else:
        outcome = "mixed_failure"

    failure_counts = Counter(categories)

    failure_categories = [
        {
            "category": category,
            "count": count,
        }
        for category, count in failure_counts.items()
    ]

    # -----------------------------------
    # PUBLIC TEST CASE BREAKDOWN
    # -----------------------------------

    public_results = [
        result
        for result in classified_results
        if result["visibility"] == "public"
    ]

    hidden_results = [
        result
        for result in classified_results
        if result["visibility"] != "public"
    ]

    public_passed = sum(
        result["passed"]
        for result in public_results
    )

    hidden_passed = sum(
        result["passed"]
        for result in hidden_results
    )

    # -----------------------------------
    # SAFE PUBLIC DIAGNOSTICS
    # -----------------------------------

    public_diagnostics = []

    for classified in public_results:

        original = classified["original"]

        public_diagnostics.append({
            "test_case_id": original["test_case_id"],
            "status": original["status"],
            "passed": classified["passed"],
            "stdout": original.get("stdout"),
            "stderr": original.get("stderr"),
            "compile_output": original.get("compile_output"),
            "message": original.get("message"),
            "time": original.get("time"),
            "memory": original.get("memory"),
        })

    # -----------------------------------
    # CANDIDATE-VISIBLE RESULT
    # -----------------------------------

    feedback = generate_feedback(
        outcome=outcome,
        tests_passed=passed_count,
        tests_total=total_count,
    )

    candidate_visible_result = {
        "outcome": outcome,
        "tests_total": total_count,
        "tests_passed": passed_count,
        "tests_failed": total_count - passed_count,
        "feedback": feedback,
        "public_diagnostics": [
            diagnostic
            for diagnostic in public_diagnostics
            if not diagnostic["passed"]
        ],
    }

    # -----------------------------------
    # INTERNAL EXECUTION ANALYSIS
    # -----------------------------------

    execution_analysis = {
        "submission_id": submission["submission_id"],
        "question_id": submission["question_id"],
        "language": submission["language"],

        "outcome": outcome,

        "tests_total": total_count,
        "tests_passed": passed_count,
        "tests_failed": total_count - passed_count,

        "public_tests": {
            "total": len(public_results),
            "passed": public_passed,
            "failed": len(public_results) - public_passed,
        },

        "hidden_tests": {
            "total": len(hidden_results),
            "passed": hidden_passed,
            "failed": len(hidden_results) - hidden_passed,
        },

        "failure_categories": failure_categories,

        "public_diagnostics": public_diagnostics,
    }



    # -----------------------------------
    # UPDATE SUBMISSION HISTORY
    # -----------------------------------

    submission_history = list(
        state.get("submission_history", [])
    )

    submission_id = submission["submission_id"]

    # Find the corresponding submission.
    history_index = next(
        (
            index
            for index in range(
                len(submission_history) - 1,
                -1,
                -1
            )
            if submission_history[index].get("submission_id")
            == submission_id
        ),
        None
    )

    if history_index is None:
        raise ValueError(
            f"Submission history entry not found: {submission_id}"
        )

    updated_record = dict(
        submission_history[history_index]
    )

    updated_record.update({

        "outcome": outcome,
        "tests_total": total_count,
        "tests_passed": passed_count,
        "tests_failed": total_count - passed_count,
        "failure_categories": failure_categories,
        "public_tests": {
            "total": len(public_results),
            "passed": public_passed,
            "failed": len(public_results) - public_passed,
        },
        "hidden_tests": {
            "total": len(hidden_results),
            "passed": hidden_passed,
            "failed": len(hidden_results) - hidden_passed,
        },
        "public_diagnostics": public_diagnostics,
    })

    submission_history[history_index] = updated_record

    return {
        "execution_analysis": execution_analysis,
        "candidate_visible_result": candidate_visible_result,
        "interaction_status": "submission_analyzed",
        "submission_history": submission_history,
    }
