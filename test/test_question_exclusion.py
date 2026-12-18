from app.question_bank.question_repository import (
    JsonQuestionRepository
)


repository = JsonQuestionRepository(
    "app/question_bank/questions.seed.json"
)

topics = ["arrays", "prefix-sum"]

all_questions = repository.find_candidates(
    topics=topics,
    limit=1000,
)

assert all_questions

first_question_id = all_questions[0]["question_id"]

filtered_questions = repository.find_candidates(
    topics=topics,
    limit=1000,
    exclude_question_ids={first_question_id},
)

filtered_ids = {
    question["question_id"]
    for question in filtered_questions
}

assert first_question_id not in filtered_ids

print("Question exclusion test passed!")
print("Original candidates:", len(all_questions))
print("Remaining candidates:", len(filtered_questions))