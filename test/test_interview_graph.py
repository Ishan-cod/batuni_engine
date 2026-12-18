
import json
from pathlib import Path

from app.interview.graph import build_interview_graph

from app.question_bank.question_repository import (
    JsonQuestionRepository
)


# 1. Question database (JSON for now)
repository = JsonQuestionRepository(
    "app/question_bank/questions.seed.json"
)


# 2. Build parent graph
interview_graph = build_interview_graph(
    repository=repository,
    include_drafts=True  # Development only
)


# 3. Input from frontend
resume_text = Path("ishanResume_IIITBHOPAL-2.txt").read_text(
    encoding="utf-8"
)

job_description = """
Backend Developer Intern

Requirements:
- Knowledge of Python or JavaScript.
- Understanding of REST APIs.
- Knowledge of SQL and relational databases.
- Understanding of data structures and algorithms.

Preferred:
- Git and Docker.

Responsibilities:
- Develop backend APIs.
- Work with database systems.
- Debug backend services.
- Collaborate with frontend developers.

Experience: 0-1 years.
"""


initial_state = {
    "resume_text": resume_text,
    "target_role": "Backend Developer Intern",
    "company_name": "Example Company",
    "job_description": job_description
}


# 4. Invoke entire interview graph
config = {
    "configurable": {
        "thread_id": "ai-vue-interview-test-001"
    }
}


print("\nStarting complete AI-VUE interview preparation...\n")

result = interview_graph.invoke(
    initial_state,
    config=config
)


# 5. Print final outputs
print("\nINTERVIEW PLAN:")
print(json.dumps(
    result["interview_plan"],
    indent=4,
    ensure_ascii=False
))


print("\nSELECTED QUESTION:")
print(result["public_question"]["title"])


print("\nPUBLIC QUESTION PAYLOAD:")
print(json.dumps(
    result["public_question"],
    indent=4,
    ensure_ascii=False
))


print("\nSELECTION METADATA:")
print(json.dumps(
    result["selection_metadata"],
    indent=4,
    ensure_ascii=False
))


print("\nAI-VUE INTERVIEW PREPARATION COMPLETED!")
