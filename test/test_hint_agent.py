
from langgraph.checkpoint.memory import InMemorySaver

from app.question_bank.question_repository import (
    JsonQuestionRepository
)

from app.interaction.graph import (
    build_interaction_graph
)


# Load an actual question from our question bank
repository = JsonQuestionRepository(
    "app/question_bank/questions.seed.json"
)

question = repository.get_by_question_id(
    "dsa.longest-subarray-sum-k.v1",
    version=1
)

if question is None:
    raise ValueError("Test question not found")


# Build interaction graph
graph = build_interaction_graph(
    checkpointer=InMemorySaver()
)


config = {
    "configurable": {
        "thread_id": "hint-test-001"
    }
}


# First candidate interaction
result = graph.invoke(
    {
        "selected_question": question,

        "event_type": "candidate_message",

        "candidate_message": (
            "I'm stuck. Please give me a hint "
            "to approach this problem."
        ),

        "hint_level": 0,
        "hints_used": 0,
        "conversation_history": []
    },
    config=config
)


print("\nINTENT:", result.get("last_intent"))

print("STATUS:", result.get("interaction_status"))

print("HINT LEVEL:", result.get("hint_level"))

print("\nAI RESPONSE:\n")

print(result.get("assistant_response", "No hint generated"))


# If first hint was generated, test progressive hints.
if result.get("last_intent") == "hint_request":

    for message in [
        "I'm still confused. Can you give me another hint?",
        "Can you guide me a little further?"
    ]:

        result = graph.invoke(
            {
                "event_type": "candidate_message",
                "candidate_message": message
            },
            config=config
        )

        print("\n----------------------------")
        print("HINT LEVEL:", result.get("hint_level"))
        print("HINT:", result.get("assistant_response"))


print("\nHINT AGENT TEST COMPLETED!")
