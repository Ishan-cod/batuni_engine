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
        max_questions=3,
    )

    started = manager.start_interview({
        "resume_text": (
            "C++ developer with experience in DSA, "
            "arrays, hash maps and backend development."
        ),
        "target_role": "Software Engineer Intern",
        "company_name": "Example Company",
        "job_description": (
            "Strong DSA and problem-solving skills required."
        ),
    })

    session_id = started["session_id"]

    first_question = started["public_question"]

    print("\nFIRST QUESTION:")
    print(first_question["title"])

    # Initialize the interaction checkpoint.
    manager.process_event(
        session_id,
        {
            "event_type": "candidate_message",
            "candidate_message": (
                "Can you clarify the problem statement?"
            ),
        }
    )

    # Request another question.
   # First initialize the interaction graph.
    first_turn = manager.process_event(
        session_id,
        {
            "event_type": "candidate_message",
            "candidate_message": "Can you clarify the problem constraints?"
        }
    )

    assert first_turn["interaction_status"] == "response_ready"


    # Candidate explicitly requests another question.
    result = manager.process_event(
        session_id,
        {
            "event_type": "candidate_message",
            "candidate_message": "I'm ready for the next coding question."
        }
    )

    print("\nNEXT QUESTION RESULT:")
    print(result)

    if result["interaction_status"] == "next_question_ready":

        second_question = result["public_question"]

        assert second_question["question_id"] != first_question["question_id"]
        assert result["question_number"] == 2

        assert result["assistant_response"]

        print("\nNEXT QUESTION:")
        print(second_question["title"])

    elif result["interaction_status"] in {
        "no_more_questions",
        "question_limit_reached",
    }:
        print(result["assistant_response"])

    else:
        raise AssertionError(
            f"Unexpected status: {result['interaction_status']}"
        )

    print("\nNatural question continuation test passed!")

    print("\nNEXT QUESTION RESULT:")
    print(result)

    if result["interaction_status"] == "next_question_ready":

        second_question = result["public_question"]

        assert (
            second_question["question_id"]
            != first_question["question_id"]
        )

        assert result["question_number"] == 2

        # Verify checkpoint state.
        config = {
            "configurable": {
                "thread_id": session_id
            }
        }

        checkpoint = manager.interaction_graph.get_state(
            config
        ).values

        assert checkpoint["current_question_index"] == 2

        assert len(checkpoint["asked_question_ids"]) == 2

        assert checkpoint["hint_level"] == 0

        print("\nSECOND QUESTION:")
        print(second_question["title"])

        print("\nNext question test passed!")

    elif result["interaction_status"] == "no_more_questions":
        print("\nNo more matching questions in the bank.")

    else:
        raise AssertionError("Unexpected question transition result")

finally:
    client.close()