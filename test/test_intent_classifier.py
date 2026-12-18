
from app.interaction.intent_classifier import (
    intent_classifier_node
)


state = {
    "event_type": "candidate_message",

    "candidate_message": (
        "Bye Bye lets end this interview"
    ),

    "selected_question": {
        "title": "Longest Subarray With Sum K"
    }
}


result = intent_classifier_node(state)


print("\nCLASSIFICATION RESULT:")
print(result)


expected_intent = "hint_request"

assert result["last_intent"] == expected_intent, (
    f"Expected {expected_intent}, "
    f"got {result['last_intent']}"
)


print("\nIntent Classifier test passed!")
