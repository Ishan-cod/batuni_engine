import os

from dotenv import load_dotenv
from langgraph.checkpoint.memory import InMemorySaver

from app.question_bank.question_repository import JsonQuestionRepository
from app.interaction.judge0_client import Judge0Client
from app.interaction.graph import build_interaction_graph
import json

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


# 2. Configure language IDs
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

    # 4. Create checkpointer and graph
    checkpointer = InMemorySaver()

    graph = build_interaction_graph(
        checkpointer=checkpointer,
        judge0_client=client
    )

    # Both events belong to the SAME interview.
    config = {
        "configurable": {
            "thread_id": "aivue-multi-turn-test-001"
        }
    }

    reference = question["reference_solution"]

    # -----------------------------------
    # TURN 1: CODE SUBMISSION
    # -----------------------------------

    print("\n===== TURN 1: CODE SUBMISSION =====")

    submission_state = {
        "event_type": "code_submitted",
        "selected_question": question,
        "current_code": reference["source_code"],
        "language": reference["language"],
        "submission_history": [],
        "conversation_history": [],
        "interview_plan": {
        "primary_dsa_topic": "Arrays & Hash Maps",
        "secondary_topics": ["Prefix Sum"],
        "difficulty": "medium",
        "coding_time_minutes": 30,
        "assessment_targets": [
            "coding",
            "technical_discussion"
        ],
        "resume_projects": [],
        "followup_areas": [
            "time and space complexity"
        ],
        "evaluation_dimensions": [
            "problem_solving",
            "coding_correctness",
            "complexity_analysis",
            "communication"
        ],
        "rationale": "Assess problem-solving and implementation."
        },

        "role_analysis": {
            "required_skills": [
                "C++",
                "Data Structures",
                "Algorithms"
            ],
            "preferred_skills": [],
            "responsibilities": [
                "Develop efficient software solutions"
            ],
            "technical_domains": [
                "Backend development"
            ]
        },
    }

    first_result = graph.invoke(
        submission_state,
        config=config
    )

    print("\nINTERVIEWER:")
    print(first_result["assistant_response"])

    assert first_result["interaction_status"] == "response_ready"

    assert first_result["execution_analysis"]["outcome"] == "accepted"

    # -----------------------------------
    # TURN 2: CANDIDATE FOLLOW-UP
    # -----------------------------------

    print("\n===== TURN 2: CANDIDATE FOLLOW-UP =====")

    second_result = graph.invoke(
        {
            "event_type": "candidate_message",
            "event_id": "followup-001",
            "candidate_message": (
                "Can you explain the time complexity "
                "of my approach?"
            ),
        },
        config=config
    )

    print("\nINTENT:")
    print(second_result.get("last_intent"))

    print("\nINTERVIEWER:")
    print(second_result.get("assistant_response"))

    # -----------------------------------
    # TURN 3: FINISH INTERVIEW
    # -----------------------------------

    print("\n===== TURN 3: FINISH INTERVIEW =====")

    final_result = graph.invoke(
        {
            "event_type": "finish_interview"
        },
        config=config
    )

    evaluation = final_result["final_evaluation"]

    print("\nFINAL EVALUATION:")
    print(json.dumps(evaluation, indent=4))

    # -----------------------------------
    # VERIFY FINAL EVALUATION
    # -----------------------------------

    assert final_result["interaction_status"] == "evaluation_completed"

    assert final_result["interview_completed"] is True

    assert final_result["final_evaluation_status"] == "completed"

    assert evaluation["overall_summary"]

    assert evaluation["dimension_assessments"]

    assert evaluation["overall_recommendation"] in {
        "strong_performance",
        "meets_expectations",
        "developing",
        "insufficient_evidence"
    }

    print("\nComplete Interview Lifecycle test passed!")

finally:
    client.close()
