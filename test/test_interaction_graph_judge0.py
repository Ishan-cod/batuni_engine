import os
import json

from dotenv import load_dotenv

from app.question_bank.question_repository import JsonQuestionRepository
from app.interaction.judge0_client import Judge0Client
from app.interaction.graph import build_interaction_graph


load_dotenv(".env")


# 1. Load question
repository = JsonQuestionRepository(
    "app/question_bank/questions.seed.json"
)

question = repository.get_by_question_id(
    "dsa.longest-subarray-sum-k.v1",
    version=1
)

if not question:
    raise ValueError("Question not found")


# 2. Configure languages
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


# 3. Initialize Judge0 client
client = Judge0Client(
    base_url=os.environ["JUDGE0_URL"],
    language_ids=language_ids,
    auth_token=os.environ.get("JUDGE0_AUTH_TOKEN") or None,
)


try:

    # 4. Build interaction graph
    graph = build_interaction_graph(
        judge0_client=client
    )

    # 5. Prepare submission event
    reference = question["reference_solution"]

    state = {
        "event_type": "code_submitted",
        "selected_question": question,
        "current_code": reference["source_code"],
        "language": reference["language"],
        "submission_history": [],
    }

    result = graph.invoke(state)

    assert result["interaction_status"] == "response_ready"

    assert result["execution_analysis"]["outcome"] == "accepted"

    assert result["candidate_visible_result"]["outcome"] == "accepted"

    assert result["assistant_response"]

    assert result["conversation_history"]

    print("\nINTERVIEWER RESPONSE:")
    print(result["assistant_response"])

    print("\nFull Interaction Graph test passed!")

finally:
    client.close()