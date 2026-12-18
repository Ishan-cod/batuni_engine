
from langgraph.checkpoint.memory import InMemorySaver

from app.interaction.graph import (
    build_interaction_graph
)


graph = build_interaction_graph(
    checkpointer=InMemorySaver()
)

config = {
    "configurable": {
        "thread_id": "ai-vue-interaction-test"
    }
}

# Simulate an already prepared interview.
# In the real application, this comes from the
# previously completed interview graph.

initial_data = {
    "selected_question": {
        "question_id": "dsa.longest-subarray-sum-k.v1",
        "title": "Longest Subarray With Sum K"
    }
}


events = [
    {
        "event_type": "candidate_message",
        "candidate_message": "Can you give me a hint?"
    },
    {
        "event_type": "code_submitted",
        "current_code": "int main() { return 0; }",
        "language": "cpp17"
    },
    {
        "event_type": "finish_interview"
    },
    {
        "event_type": "time_expired"
    }
]


for event in events:

    result = graph.invoke(
        {
            **initial_data,
            **event
        },
        config=config
    )

    print("\nResult:")
    print(result["event_route"])
    print(result["interaction_status"])
