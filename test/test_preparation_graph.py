import json
from uuid import uuid4
from pathlib import Path

from app.preparation.graph import preparation_graph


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
- Familiarity with Git and Docker is preferred.

Responsibilities:
- Develop backend APIs.
- Work with database systems.
- Debug and optimize backend services.
- Collaborate with frontend developers.

Experience: 0-1 years.
"""


initial_state = {
    "resume_text": resume_text,

    "target_role": "Backend Developer Intern",

    "company_name": "Example Company",

    "job_description": job_description
}


# Unique ID for this test execution
config = {
    "configurable": {
        "thread_id": f"prep-{uuid4()}"
    }
}


print("Starting Interview Preparation...\n")


result = preparation_graph.invoke(
    initial_state,
    config=config
)


print("\n\nRESUME ANALYSIS:")
print(json.dumps(
    result["resume_analysis"],
    indent=4
))


print("\nROLE ANALYSIS:")
print(json.dumps(
    result["role_analysis"],
    indent=4
))


print("\nINTERVIEW PLAN:")
print(json.dumps(
    result["interview_plan"],
    indent=4
))


print("\nPreparation graph completed successfully!")


# Inspect the persisted final state
snapshot = preparation_graph.get_state(config)

print("\nCheckpointed state keys:")
print(list(snapshot.values.keys()))
