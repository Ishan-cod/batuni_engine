
import json
from time import perf_counter

from app.preparation.role_analyzer import role_analyzer_node


job_description = """
Backend Developer Intern

We are looking for a backend developer intern.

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


state = {
    "target_role": "Backend Developer Intern",
    "company_name": "Example Company",
    "job_description": job_description
}


start = perf_counter()

result = role_analyzer_node(state)

elapsed = perf_counter() - start

print("\nROLE ANALYSIS:")
print(
    json.dumps(
        result["role_analysis"],
        indent=4,
        ensure_ascii=False
    )
)

print(f"\nExecution time: {elapsed:.2f} seconds")
