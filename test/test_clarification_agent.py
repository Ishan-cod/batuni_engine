
from app.question_bank.question_repository import (
    JsonQuestionRepository
)

from app.interaction.clarification_agent import (
    clarification_agent_node
)


repository = JsonQuestionRepository(
    "app/question_bank/questions.seed.json"
)

question = repository.get_by_question_id(
    "dsa.longest-subarray-sum-k.v1",
    version=1
)

if question is None:
    raise ValueError("Question not found")


state = {
    "selected_question": question,

    "candidate_message": (
        "Can the array contain negative numbers?"
    ),

    "conversation_history": []
}


result = clarification_agent_node(state)


print("\nAI CLARIFICATION:\n")

print(result["assistant_response"])


print("\nSTATUS:")
print(result["interaction_status"])


assert result["assistant_response"]

assert (
    result["interaction_status"] == "response_ready"
)

print("\nClarification Agent test passed!")
