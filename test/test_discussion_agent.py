
from app.question_bank.question_repository import (
    JsonQuestionRepository
)

from app.interaction.discussion_agent import (
    discussion_agent_node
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

    "last_intent": "approach_discussion",

    "candidate_message": (
        "I think I can solve this using sliding window. "
        "I will maintain two pointers and shrink the "
        "window whenever the sum exceeds K."
    ),

    "current_code": "",

    "language": "cpp17",

    "conversation_history": []
}


result = discussion_agent_node(state)


print("\nDISCUSSION RESPONSE:\n")

print(result["assistant_response"])


print("\nSTATUS:")
print(result["interaction_status"])


assert result["assistant_response"]

assert (
    result["interaction_status"] == "response_ready"
)

print("\nDiscussion Agent test passed!")
