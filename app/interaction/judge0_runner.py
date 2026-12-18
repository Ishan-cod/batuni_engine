
from datetime import datetime, timezone
from uuid import uuid4

from app.interaction.judge0_client import Judge0Client


LANGUAGE_ALIASES = {
    "cpp": "cpp17",
    "c++": "cpp17",
    "python": "python3",
    "java": "java17",
}


def build_judge0_runner(client: Judge0Client):

    def judge0_runner_node(state: dict) -> dict:

        if state.get("event_type") != "code_submitted":
            raise ValueError(
                "Judge0 Runner requires code_submitted event"
            )

        question = state.get("selected_question")

        if not question:
            raise ValueError("Selected question is missing")

        source_code = state.get(
            "current_code", ""
        ).strip()

        language = state.get(
            "language", ""
        ).lower().strip()

        if not source_code:
            raise ValueError("Source code is empty")

        language = LANGUAGE_ALIASES.get(
            language,
            language
        )

        supported_languages = question.get(
            "supported_languages", []
        )

        if language not in supported_languages:
            raise ValueError(
                f"Language {language} is not supported "
                "for this question"
            )

        # --------------------------------
        # Collect PUBLIC test cases
        # --------------------------------

        testcases = []

        for index, example in enumerate(
            question.get("examples", []),
            start=1
        ):

            testcases.append({
                "test_case_id": example.get(
                    "example_id",
                    f"public-{index}"
                ),

                "visibility": "public",

                "input": example["input"],

                "expected_output": example["output"],
            })

        # --------------------------------
        # Collect HIDDEN test cases
        # --------------------------------

        for index, test in enumerate(
            question.get("hidden_test_cases", []),
            start=1
        ):

            testcases.append({
                "test_case_id": test.get(
                    "test_case_id",
                    f"hidden-{index}"
                ),

                "visibility": "hidden",

                "input": test["input"],

                "expected_output": test["expected_output"],
            })

        if not testcases:
            raise ValueError(
                "Question has no test cases"
            )

        execution_limits = question.get(
            "execution_limits", {}
        )

        print(
            f"\nRunning {len(testcases)} test cases on Judge0...",
            flush=True
        )

        # --------------------------------
        # Execute using Judge0
        # --------------------------------

        raw_results = client.execute_testcases(
            source_code=source_code,
            language=language,
            testcases=testcases,
            execution_limits=execution_limits,
        )

        # --------------------------------
        # Prepare internal results
        # --------------------------------

        test_results = []

        for testcase, result in zip(
            testcases,
            raw_results
        ):

            item = {
                "test_case_id": testcase["test_case_id"],

                "visibility": testcase["visibility"],

                "status": result["status"],

                "status_id": result["status_id"],

                "passed": result["passed"],

                "time": result["time"],

                "memory": result["memory"],
            }

            # Keep diagnostics from public test cases.
            # Never store hidden input/output in the result.
            if testcase["visibility"] == "public":

                item["stdout"] = result["stdout"]

                item["stderr"] = result["stderr"]

                item["compile_output"] = result["compile_output"]

                item["message"] = result["message"]

            test_results.append(item)

        passed_count = sum(
            result["passed"]
            for result in raw_results
        )

        total_count = len(raw_results)

        submission_id = state.get(
            "submission_id"
        ) or str(uuid4())

        submission = {
            "submission_id": submission_id,

            "question_id": question["question_id"],

            "language": language,

            "status": "completed",

            "tests_total": total_count,

            "tests_passed": passed_count,

            "tests_failed": total_count - passed_count,

            "all_passed": passed_count == total_count,

            "test_results": test_results,

            "created_at": datetime.now(
                timezone.utc
            ).isoformat(),
        }

        # Preserve previous submission history.
        history = list(
            state.get("submission_history", [])
        )

        history.append({
            "submission_id": submission_id,

            "question_id": question["question_id"],

            "language": language,

            "source_code": source_code,

            "tests_total": total_count,

            "tests_passed": passed_count,

            "tests_failed": total_count - passed_count,

            "all_passed": passed_count == total_count,

            "created_at": submission["created_at"],
        })

        print(
            f"Passed {passed_count}/{total_count} test cases.",
            flush=True
        )

        return {
            "latest_submission": submission,

            "submission_history": history,

            "interaction_status": "submission_executed"
        }

    return judge0_runner_node
