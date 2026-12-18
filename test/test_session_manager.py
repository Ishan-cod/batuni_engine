import os

from dotenv import load_dotenv

from app.question_bank.question_repository import JsonQuestionRepository
from app.interaction.judge0_client import Judge0Client
from app.interview.session_manager import InterviewSessionManager


load_dotenv(".env")

repository = JsonQuestionRepository(
    "app/question_bank/questions.seed.json"
)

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

client = Judge0Client(
    base_url=os.environ["JUDGE0_URL"],
    language_ids=language_ids,
    auth_token=os.environ.get("JUDGE0_AUTH_TOKEN") or None,
)

try:
    manager = InterviewSessionManager(
        repository=repository,
        judge0_client=client,
    )

    # Start interview
    started = manager.start_interview({
        "resume_text": "Computer Science student with C++ and Python experience.",
        "target_role": "Software Engineer Intern",
        "company_name": "Example Company",
        "job_description": "Strong DSA and problem-solving skills required.",
    })

    session_id = started["session_id"]

    print("SESSION:", session_id)
    print("QUESTION:", started["public_question"]["title"])

    # Candidate's first event
    result = manager.process_event(
        session_id,
        {
            "event_type": "candidate_message",
            "candidate_message": "Can you explain the input constraints?",
        }
    )

    print("\nINTERVIEWER:")
    print(result["assistant_response"])

    assert result["assistant_response"]

    # Candidate finishes
    final_result = manager.process_event(
        session_id,
        {
            "event_type": "finish_interview",
        }
    )

    assert final_result["interview_completed"] is True

    print("\nSESSION MANAGER TEST PASSED!")

finally:
    client.close()