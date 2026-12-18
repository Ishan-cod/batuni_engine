
import os
import json

from dotenv import load_dotenv

from app.question_bank.question_repository import (
    JsonQuestionRepository
)

from app.interaction.judge0_client import (
    Judge0Client
)

from app.interaction.judge0_runner import (
    build_judge0_runner
)


load_dotenv(".env")


# 1. Load question from JSON database
repository = JsonQuestionRepository(
    "app/question_bank/questions.seed.json"
)

question = repository.get_by_question_id(
    "dsa.longest-subarray-sum-k.v1",
    version=1
)

if not question:
    raise ValueError("Question not found")


# 2. Load configured language IDs
language_env = {
    "cpp17": "JUDGE0_CPP17_ID",
    "python3": "JUDGE0_PYTHON3_ID",
    "java17": "JUDGE0_JAVA17_ID",
}

language_ids = {
    language: int(os.environ[env_name])
    for language, env_name in language_env.items()
    if os.environ.get(env_name)
}


# 3. Create Judge0 client
client = Judge0Client(
    base_url=os.environ["JUDGE0_URL"],
    language_ids=language_ids,
    auth_token=os.environ.get("JUDGE0_AUTH_TOKEN") or None,
)


try:

    # 4. Initialize runner
    runner = build_judge0_runner(client)

    # 5. Get reference solution
    reference = question["reference_solution"]

    state = {
        "event_type": "code_submitted",

        "selected_question": question,

        "current_code": reference["source_code"],

        "language": reference["language"],

        "submission_history": [],
    }

    # 6. Execute
    result = runner(state)

    submission = result["latest_submission"]

    print("\nSUBMISSION SUMMARY:")

    print(json.dumps({
        "status": submission["status"],
        "language": submission["language"],
        "tests_total": submission["tests_total"],
        "tests_passed": submission["tests_passed"],
        "tests_failed": submission["tests_failed"],
        "all_passed": submission["all_passed"],
    }, indent=4))

    print("\nINDIVIDUAL TEST RESULTS:")

    for test in submission["test_results"]:

        print(
            test["test_case_id"],
            "->",
            test["status"]
        )

        if test["visibility"] == "public" and not test["passed"]:
            for field in ("message", "compile_output", "stderr"):
                detail = test.get(field)
                if detail:
                    print(f"  {field}: {detail}")

    assert submission["all_passed"], (
        "Reference solution did not pass all tests."
    )

    print("\nJudge0 Runner test passed!")

finally:
    client.close()
